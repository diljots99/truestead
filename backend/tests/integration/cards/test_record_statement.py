"""T023, T035: recording a statement: idempotent, supersedes, flags mismatches."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.cards.application import dto, public
from pfm.cards.application import events as card_events
from pfm.cards.application.errors import IdentityFailed
from pfm.cards.infrastructure.models import (
    AddOnCard,
    CardLineClassification,
    CardLineHolder,
    CardStatement,
    CardStatementPoints,
    SummaryMismatch,
)
from pfm.common import events
from tests.integration.cards.conftest import call, spend, summary, vault_document

pytestmark = pytest.mark.django_db
D = Decimal


def entry_ids(*txs: dict[str, Any]) -> list[uuid.UUID]:
    return [uuid.UUID(t["id"]) for t in txs]


def test_a_clean_statement_is_recorded_and_listed_in_dues(owner_client, card, profile) -> None:
    seen: list[Any] = []
    events.register(card_events.CardBillRecorded, seen.append)
    try:
        buy = spend(owner_client, card, "2026-11-10", "15000.00")
        s = summary(opening=D("8460.00"), payments_credits=D("0"))
        result = public.record_statement(
            uuid.UUID(card["id"]), s, dto.DocumentRef(vault_document("a")), entry_ids(buy)
        )
    finally:
        events.clear(card_events.CardBillRecorded)
    assert result.mismatches == () and not result.already_recorded
    row = CardStatement.objects.get(id=result.statement_id)
    assert (row.total_due, row.fact_status, row.identity_result) == (
        D("23460.00"),
        "verified",
        "balanced",
    )
    assert len(seen) == 1 and seen[0].total_due == D("23460.00")
    dues = call(owner_client, "get", "/card-dues").json()["results"]
    assert [(d["status"], d["total_due"]["amount"], d["card"]["last4"]) for d in dues] == [
        ("due", "23460.00", "4321")
    ]
    detail = call(owner_client, "get", f"/cards/{card['id']}/statements/{row.id}").json()
    assert detail["fact_status"] == "verified" and detail["mismatches"] == []


def test_identity_failure_stores_nothing(owner_client, card) -> None:
    bad = summary(total_due=D("23460.01"))
    check = public.check_summary(uuid.UUID(card["id"]), bad)
    assert (check.balanced, check.difference) == (False, D("0.01"))
    assert public.check_summary(uuid.UUID(card["id"]), summary()).balanced
    with pytest.raises(IdentityFailed) as failure:
        public.record_statement(
            uuid.UUID(card["id"]), bad, dto.DocumentRef(vault_document("b")), []
        )
    assert failure.value.difference == D("0.01")
    assert CardStatement.objects.count() == 0


def test_same_document_is_idempotent_and_a_correction_supersedes(owner_client, card) -> None:
    doc = vault_document("c")
    account = uuid.UUID(card["id"])
    first = public.record_statement(account, summary(), dto.DocumentRef(doc), [])
    again = public.record_statement(account, summary(), dto.DocumentRef(doc), [])
    assert again.already_recorded and again.statement_id == first.statement_id
    corrected = summary(purchases=D("15100.00"), total_due=D("23560.00"))
    second = public.record_statement(account, corrected, dto.DocumentRef(vault_document("d")), [])
    assert second.superseded_id == first.statement_id
    assert CardStatement.objects.get(id=first.statement_id).superseded_by_id == second.statement_id
    assert CardStatement.objects.count() == 2
    listing = call(owner_client, "get", f"/cards/{card['id']}/statements").json()["results"]
    assert [r["total_due"]["amount"] for r in listing] == ["23560.00"]


def test_lines_that_disagree_with_the_summary_are_flagged_not_unposted(owner_client, card) -> None:
    buy = spend(owner_client, card, "2026-11-10", "15000.00", "Shop")
    fee = spend(owner_client, card, "2026-11-11", "90.00", "Late payment fee")
    gst = spend(owner_client, card, "2026-11-11", "16.20", "IGST on fee")
    s = summary(
        opening=D("0"),
        purchases=D("15000.00"),
        fees=D("100.00"),
        taxes=D("18.00"),
        payments_credits=D("0"),
        total_due=D("15118.00"),
    )
    result = public.record_statement(
        uuid.UUID(card["id"]), s, dto.DocumentRef(vault_document("e")), entry_ids(buy, fee, gst)
    )
    assert {m.kind: (m.summary_amount, m.lines_amount) for m in result.mismatches} == {
        "fees": (D("100.00"), D("90.00")),
        "taxes": (D("18.00"), D("16.20")),
    }
    assert SummaryMismatch.objects.count() == 2
    types = dict(CardLineClassification.objects.values_list("charge_type", "entry_id"))
    assert set(types) == {"late_fee", "tax_on_charge"}
    detail = call(
        owner_client, "get", f"/cards/{card['id']}/statements/{result.statement_id}"
    ).json()
    assert {m["kind"] for m in detail["mismatches"]} == {"fees", "taxes"}


def test_totals_only_summary_compares_purchases_and_payments(owner_client, card) -> None:
    buy = spend(owner_client, card, "2026-11-10", "5000.00")
    s = summary(
        opening=D("0"),
        purchases=D("5100.00"),
        payments_credits=D("0"),
        total_due=D("5100.00"),
        breakdown_known=False,
    )
    result = public.record_statement(
        uuid.UUID(card["id"]), s, dto.DocumentRef(vault_document("f")), entry_ids(buy)
    )
    assert [m.kind for m in result.mismatches] == ["purchases"]


def test_purchases_are_compared_when_no_emi_is_billed(owner_client, card) -> None:
    buy = spend(owner_client, card, "2026-11-10", "5000.00")
    s = summary(
        opening=D("0"), purchases=D("5200.00"), payments_credits=D("0"), total_due=D("5200.00")
    )
    result = public.record_statement(
        uuid.UUID(card["id"]), s, dto.DocumentRef(vault_document("g")), entry_ids(buy)
    )
    assert {m.kind for m in result.mismatches} == {"purchases"}


def test_points_chain_and_flags(owner_client, card) -> None:
    account = uuid.UUID(card["id"])
    first = summary(
        points=dto.PointsLine(opening=100, earned=50, redeemed=0, expired=0, closing=150)
    )
    public.record_statement(account, first, dto.DocumentRef(vault_document("h")), [])
    second = summary(
        statement_date=dt.date(2026, 12, 18),
        due_date=dt.date(2027, 1, 7),
        points=dto.PointsLine(
            opening=140,
            earned=10,
            closing=170,
            expiring_soon_points=20,
            expiring_on=dt.date(2026, 12, 30),
        ),
    )
    r = public.record_statement(account, second, dto.DocumentRef(vault_document("i")), [])
    assert set(r.flags) == {"points_chain_broken", "points_not_continuous"}
    assert CardStatementPoints.objects.filter(chain_ok=False).count() == 1


def test_add_on_spend_is_attributed_from_the_first_import(
    owner_client, card, profile, folks
) -> None:
    AddOnCard.objects.create(profile=profile, holder_person_id=folks["spouse"], last4="9988")
    mine = spend(owner_client, card, "2026-11-10", "100.00")
    theirs = spend(owner_client, card, "2026-11-11", "200.00")
    holders = [
        dto.LineHolder(uuid.UUID(mine["id"])),
        dto.LineHolder(uuid.UUID(theirs["id"]), last4="9988"),
    ]
    public.record_statement(
        uuid.UUID(card["id"]), summary(), dto.DocumentRef(vault_document("j")), [], holders
    )
    rows = {str(h.entry_id): h.person_id for h in CardLineHolder.objects.all()}
    assert rows[theirs["id"]] == folks["spouse"] and rows[mine["id"]] == folks["owner"]


def test_a_non_card_cannot_record(owner_client, bank) -> None:
    from pfm.common.problems import Problem

    with pytest.raises(Problem):
        public.record_statement(
            uuid.UUID(bank["id"]), summary(), dto.DocumentRef(vault_document("k")), []
        )


def test_manual_bill_is_derived_audited_and_supersedes(owner_client, card) -> None:
    body = {
        "statement_date": "2026-11-18",
        "due_date": "2026-12-07",
        "total_due": {"amount": "5000.00", "currency": "INR"},
        "minimum_due": {"amount": "250.00", "currency": "INR"},
    }
    made = call(owner_client, "post", f"/cards/{card['id']}/statements", body)
    assert made.status_code == 201, made.json()
    assert (made.json()["source"], made.json()["fact_status"]) == ("owner", "derived")
    body["total_due"]["amount"] = "5100.00"
    assert call(owner_client, "post", f"/cards/{card['id']}/statements", body).status_code == 201
    assert CardStatement.objects.filter(superseded_by__isnull=True).count() == 1
    early = {**body, "due_date": "2026-11-01"}
    assert call(owner_client, "post", f"/cards/{card['id']}/statements", early).status_code == 422
    neg = {**body, "minimum_due": {"amount": "-1", "currency": "INR"}}
    assert call(owner_client, "post", f"/cards/{card['id']}/statements", neg).status_code == 422
    from pfm.audit.infrastructure.models import AuditRecord

    assert AuditRecord.objects.filter(action="manual_bill").count() == 2

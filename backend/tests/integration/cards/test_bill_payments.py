"""T039, T049: bill status follows matched payments; one-sided transfers are not counted."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.accounts.application import events as account_events
from pfm.cards.application import dto, public
from pfm.cards.application import events as card_events
from pfm.common import events
from tests.integration.cards.conftest import (
    bill,
    call,
    link_pending,
    pay,
    record,
    summary,
    tx,
    vault_document,
)

pytestmark = pytest.mark.django_db
D = Decimal


def test_paid_in_full_on_time_in_two_payments(owner_client, bank, card) -> None:
    sid = record(card, "a").statement_id
    assert bill(owner_client, card, sid)["status"] == "due"
    pay(owner_client, bank, card, "2026-11-20", "10000.00")
    partly = bill(owner_client, card, sid)
    assert (partly["status"], partly["applied"]["amount"], partly["remaining"]["amount"]) == (
        "partly_paid",
        "10000.00",
        "13460.00",
    )
    pay(owner_client, bank, card, "2026-11-25", "13460.00")
    done = bill(owner_client, card, sid)
    assert (done["status"], done["on_time"], done["interest_warning"]) == (
        "paid_in_full",
        True,
        False,
    )
    assert [p["amount"]["amount"] for p in done["payments"]] == ["10000.00", "13460.00"]


def test_minimum_only_warns_and_estimates_then_compares_with_the_next_statement(
    owner_client, bank, card
) -> None:
    owner_client.post(
        f"/api/v1/cards/{card['id']}/cycle",
        {
            "effective_from": "2026-04-01",
            "statement_day": 18,
            "due_days": 20,
            "monthly_rate": "3.75",
            "gst_rate": "18",
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="cyc-0000000001",
    )
    sid = record(
        card, "o", statement_date=dt.date(2026, 10, 18), due_date=dt.date(2026, 11, 7)
    ).statement_id
    pay(owner_client, bank, card, "2026-11-05", "1180.00")
    b = bill(owner_client, card, sid)
    assert (b["status"], b["interest_warning"]) == ("minimum_paid", True)
    est = b["estimate"]
    assert (est["label"], est["fact_status"], est["interest"]["amount"], est["gst"]["amount"]) == (
        "estimate",
        "derived",
        "835.50",
        "150.39",
    )
    assert b["actual_vs_estimate"] is None
    record(
        card,
        "n",
        statement_date=dt.date(2026, 11, 18),
        due_date=dt.date(2026, 12, 7),
        interest=D("900.00"),
        opening=D("9100.00"),
        payments_credits=D("0"),
        total_due=D("25000.00"),
    )
    cmp = bill(owner_client, card, sid)["actual_vs_estimate"]
    assert (cmp["actual"]["amount"], cmp["estimate"]["amount"], cmp["difference"]["amount"]) == (
        "900.00",
        "835.50",
        "64.50",
    )


def test_below_minimum_is_overdue_and_without_a_rate_there_is_no_estimate(
    owner_client, bank, card
) -> None:
    sid = record(
        card, "p", statement_date=dt.date(2026, 10, 18), due_date=dt.date(2026, 11, 7)
    ).statement_id
    pay(owner_client, bank, card, "2026-11-05", "500.00")
    b = bill(owner_client, card, sid)
    assert (b["status"], b["estimate"]) == ("overdue", None)


def test_a_one_sided_payment_is_unconfirmed_until_linked_and_the_change_is_published(
    owner_client, bank, card
) -> None:
    seen: list[Any] = []
    events.register(card_events.CardBillStatusChanged, seen.append)
    try:
        sid = record(card, "q").statement_id
        pay(owner_client, bank, card, "2026-11-20", "23460.00", link=False)
        b = bill(owner_client, card, sid)
        assert (b["status"], b["flags"], b["unconfirmed"]["amount"], b["applied"]["amount"]) == (
            "due",
            ["payment_not_confirmed"],
            "23460.00",
            "0.00",
        )
        link_pending(owner_client)
        assert bill(owner_client, card, sid)["status"] == "paid_in_full"
        assert [(e.old, e.new) for e in seen] == [("due", "paid_in_full")]
        match = owner_client.get("/api/v1/transfer-matches").json()["results"][0]
        seen.clear()
        un = owner_client.post(
            f"/api/v1/transfer-matches/{match['id']}/unlink",
            {"reason": "Wrong pair"},
            format="json",
            HTTP_IDEMPOTENCY_KEY="unl-0000000001",
        )
        assert un.status_code == 200
        assert [(e.old, e.new) for e in seen] == [("paid_in_full", "due")]
    finally:
        events.clear(card_events.CardBillStatusChanged)


def test_events_for_accounts_that_are_not_cards_are_ignored(owner_client, bank) -> None:
    events.publish(
        account_events.TransferLinked(uuid.uuid4(), (uuid.UUID(bank["id"]), uuid.uuid4()), ())
    )


def test_refunds_are_credits_received_not_payments(owner_client, bank, card) -> None:
    sid = record(card, "r").statement_id
    tx(
        owner_client,
        "income",
        "2026-11-22",
        "300.00",
        to_account_id=card["ledger_account_id"],
        description="Refund",
    )
    b = bill(owner_client, card, sid)
    assert b["applied"]["amount"] == "0.00"
    assert [c["amount"]["amount"] for c in b["credits_received"]] == ["300.00"]


def test_outside_payment_counts_once_confirmed(owner_client, card, folks) -> None:
    sid = record(card, "s").statement_id
    credit = tx(
        owner_client,
        "income",
        "2026-11-22",
        "5000.00",
        to_account_id=card["ledger_account_id"],
        description="Friend paid",
    )
    url = f"/cards/{card['id']}/outside-payments"
    body = {"entry_id": credit["id"], "treatment": "gift", "payer_name": "Ravi", "confirmed": False}
    assert call(owner_client, "post", url, body).status_code == 201
    assert bill(owner_client, card, sid)["applied"]["amount"] == "0.00"
    assert bill(owner_client, card, sid)["flags"] == ["payment_not_confirmed"]
    assert call(owner_client, "post", url, body).status_code == 409
    other = tx(
        owner_client, "income", "2026-11-23", "1000.00", to_account_id=card["ledger_account_id"]
    )
    ok = call(
        owner_client,
        "post",
        url,
        {
            "entry_id": other["id"],
            "treatment": "other",
            "payer_person_id": str(folks["friend"]),
            "confirmed": True,
        },
    )
    assert ok.status_code == 201 and ok.json()["confirmed"] is True
    assert bill(owner_client, card, sid)["applied"]["amount"] == "1000.00"
    loan = tx(
        owner_client, "income", "2026-11-24", "700.00", to_account_id=card["ledger_account_id"]
    )
    made = call(
        owner_client,
        "post",
        url,
        {"entry_id": loan["id"], "treatment": "loan", "payer_name": "Ravi", "confirmed": True},
    )
    assert made.json()["confirmed"] is False and made.json()["note"]
    assert call(
        owner_client, "post", url, {"entry_id": credit["id"], "treatment": "gift"}
    ).status_code in (409, 422)
    assert (
        call(
            owner_client,
            "post",
            url,
            {"entry_id": str(uuid.uuid4()), "treatment": "gift", "payer_name": "X"},
        ).status_code
        == 422
    )
    assert (
        call(
            owner_client, "post", url, {"entry_id": str(uuid.uuid4()), "treatment": "gift"}
        ).status_code
        == 422
    )


def test_a_bill_without_a_due_date_is_listed_as_unknown(owner_client, card) -> None:
    from pfm.cards.application import public as p

    p.record_statement(
        uuid.UUID(card["id"]),
        summary(due_date=None, minimum_due=None),
        dto.DocumentRef(vault_document("u")),
        [],
    )
    bills = call(owner_client, "get", f"/cards/{card['id']}/bills").json()["results"]
    assert [b["status"] for b in bills] == ["due_date_unknown"]
    assert call(owner_client, "get", "/card-dues").json()["results"] == []


def test_upcoming_and_expected_dues_for_other_modules(owner_client, bank, card, folks) -> None:
    record(card, "v")
    dues = public.upcoming_dues(dt.date(2026, 11, 30), 14)
    assert [(d.card_name, d.last4, d.total_due, d.status) for d in dues] == [
        ("OneCard", "4321", D("23460.00"), "due")
    ]
    assert public.upcoming_dues(dt.date(2026, 11, 30), 2) == []
    assert public.expected_dues(dt.date(2026, 11, 30), 60) == []
    owner_client.post(
        f"/api/v1/cards/{card['id']}/cycle",
        {"effective_from": "2026-04-01", "statement_day": 18, "due_days": 20},
        format="json",
        HTTP_IDEMPOTENCY_KEY="cyc-0000000002",
    )
    [expected] = public.expected_dues(dt.date(2026, 11, 30), 60)
    assert (expected.statement_date, expected.due_date, expected.fact_status) == (
        dt.date(2026, 12, 18),
        dt.date(2027, 1, 7),
        "inferred",
    )
    assert public.expected_dues(dt.date(2026, 11, 30), 5) == []

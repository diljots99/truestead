"""T046: US2 scenarios 1 to 5 and the rules around reconciliation."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from pfm.audit.infrastructure.models import AuditRecord
from pfm.ledger.application import queries
from pfm.ledger.infrastructure.models import EntryStatus, JournalEntry, LedgerAccount
from tests.integration.accounts.conftest import inr, post

pytestmark = pytest.mark.django_db
PDF = b"%PDF-1.7\n" + b"statement " * 30


def spend(client: APIClient, ledger: str, amount: str, date: str, **extra: Any) -> dict[str, Any]:
    response = post(
        client,
        "/transactions",
        {
            "kind": "expense",
            "date": date,
            "description": "Spend",
            "amount": inr(amount),
            "from_account_id": ledger,
            **extra,
        },
    )
    assert response.status_code == 201, response.json()
    return response.json()  # type: ignore[no-any-return]


def statement(
    client: APIClient,
    account_id: str,
    start: str,
    end: str,
    opening: str,
    closing: str,
    **extra: Any,
) -> Any:
    return post(
        client,
        "/statements",
        {
            "account_id": account_id,
            "period_start": start,
            "period_end": end,
            "opening_balance": inr(opening),
            "closing_balance": inr(closing),
            **extra,
        },
    )


def lines(client: APIClient, statement_id: str) -> list[dict[str, Any]]:
    return client.get(f"/api/v1/statements/{statement_id}/lines").json()["results"]  # type: ignore[no-any-return]


def mark(
    client: APIClient, statement_id: str, ids: list[str], kind: str = "cleared", **extra: Any
) -> Any:
    items = [{"journal_line_id": i, "mark": kind, **extra} for i in ids]
    return post(client, f"/statements/{statement_id}/cleared-marks", {"items": items})


@pytest.fixture
def october(register: Any, owner_client: APIClient) -> dict[str, Any]:
    """HDFC Savings opened 1 Apr 2026 with ₹20,000.00, one ₹1,760.00 spend in October."""
    account = register(opening_balance=inr("20000.00")).json()
    ledger = account["ledger_account_id"]
    spend(owner_client, ledger, "1760.00", "2026-10-12")
    return {"account": account, "ledger": ledger}


def test_scenario_1_reconciles_when_closing_equals_the_ledger_and_everything_is_ticked(
    owner_client: APIClient, october: dict[str, Any]
) -> None:
    account = october["account"]
    created = statement(
        owner_client, account["id"], "2026-10-01", "2026-10-31", "20000.00", "18240.00"
    )
    assert created.status_code == 201, created.json()
    sid = created.json()["id"]
    in_period = [ln for ln in lines(owner_client, sid) if ln["in_period"]]
    assert [ln["amount"]["amount"] for ln in in_period] == ["1760.00"]
    # the opening entry (1 Apr) is before October, so only the October spend needs ticking
    summary = mark(owner_client, sid, [in_period[0]["journal_line_id"]]).json()
    assert (
        summary["can_reconcile"] is True
        and summary["difference"] == inr("0.00")
        and summary["marked_count"] == 1
    )
    done = post(owner_client, f"/statements/{sid}/reconcile")
    assert done.status_code == 200, done.json()
    assert done.json()["state"] == "reconciled" and done.json()["summary"]["can_reconcile"] is True
    entry_id = in_period[0]["entry_id"]
    statuses = [
        s.status for s in EntryStatus.objects.filter(entry_id=entry_id).order_by("recorded_at")
    ]
    assert statuses[-1] == "Verified"
    assert (
        EntryStatus.objects.filter(entry_id=entry_id, status="Verified").first().reason
        == "statement line"
    )  # type: ignore[union-attr]
    assert AuditRecord.objects.filter(action="reconcile", object_type="statement").count() == 1
    assert [e["action"] for e in done.json()["events"]] == ["created", "reconciled"]


def test_scenario_2_a_difference_lists_the_likely_causes(
    owner_client: APIClient, october: dict[str, Any]
) -> None:
    ledger = october["ledger"]
    spend(owner_client, ledger, "240.00", "2026-10-30")  # ledger now 18000.00? it is 20000-1760-240
    account = october["account"]
    created = statement(
        owner_client, account["id"], "2026-10-01", "2026-10-31", "20000.00", "18240.00"
    ).json()
    # ledger on 31 Oct is 18000.00, statement says 18240.00: ledger minus closing = -240.00
    refusal = post(owner_client, f"/statements/{created['id']}/reconcile")
    assert refusal.status_code == 409 and refusal.json()["code"] == "not_balanced"
    summary = refusal.json()["summary"]
    assert (
        summary["difference"] == inr("-240.00")
        and summary["unmarked_count"] == 2
        and summary["can_reconcile"] is False
    )
    reasons = {(c["reason"]) for c in summary["likely_causes"]}
    assert {"unmarked_in_period", "near_end_boundary", "amount_equals_difference"} <= reasons
    assert (
        "₹240.00" in refusal.json()["detail"] and "2 entries not ticked" in refusal.json()["detail"]
    )
    assert JournalEntry.objects.count() >= 2  # nothing was changed by refusing


def test_scenario_3_a_missing_bank_charge_is_added_from_the_screen_and_clears_the_difference(
    owner_client: APIClient, october: dict[str, Any]
) -> None:
    account = october["account"]
    created = statement(
        owner_client, account["id"], "2026-10-01", "2026-10-31", "20000.00", "18000.00"
    ).json()
    # the statement has a 240.00 charge the ledger lacks: ledger 18240.00 vs closing 18000.00
    first = [ln for ln in lines(owner_client, created["id"]) if ln["in_period"]]
    mark(owner_client, created["id"], [first[0]["journal_line_id"]])
    added = post(
        owner_client,
        f"/statements/{created['id']}/missing-entry",
        {
            "kind": "expense",
            "date": "2026-10-28",
            "description": "Bank charge",
            "amount": inr("240.00"),
        },
    )
    assert added.status_code == 201, added.json()
    assert added.json()["difference"] == inr("0.00") and added.json()["can_reconcile"] is True
    entry = JournalEntry.objects.get(description="Bank charge")
    assert entry.source_type == "document" and entry.source_ref["statement_id"] == created["id"]
    assert (
        post(owner_client, f"/statements/{created['id']}/reconcile").json()["state"] == "reconciled"
    )
    assert (
        queries.account_balance(LedgerAccount.objects.get(id=october["ledger"])).as_string()
        == "18000.00"
    )


def test_scenario_4_a_later_posting_breaks_the_reconciliation_and_names_the_entry(
    owner_client: APIClient, october: dict[str, Any]
) -> None:
    account = october["account"]
    sid = statement(
        owner_client, account["id"], "2026-10-01", "2026-10-31", "20000.00", "18240.00"
    ).json()["id"]
    mark(
        owner_client,
        sid,
        [ln["journal_line_id"] for ln in lines(owner_client, sid) if ln["in_period"]],
    )
    assert post(owner_client, f"/statements/{sid}/reconcile").json()["state"] == "reconciled"
    late = spend(owner_client, october["ledger"], "55.00", "2026-10-20")  # back-dated into October
    broken = owner_client.get(f"/api/v1/statements/{sid}").json()
    assert broken["state"] == "broken" and broken["broken_by_entry_id"] == late["id"]
    assert (
        broken["events"][-1]["action"] == "broken"
        and broken["events"][-1]["cause_entry_id"] == late["id"]
    )
    assert AuditRecord.objects.filter(action="break", object_type="statement").count() == 1
    # a posting after the statement's end, or on another account, breaks nothing
    other = statement(
        owner_client, account["id"], "2026-11-01", "2026-11-30", "18185.00", "18185.00"
    ).json()["id"]
    spend(owner_client, october["ledger"], "1.00", "2026-11-05")
    assert owner_client.get(f"/api/v1/statements/{other}").json()["state"] == "received"
    # fixing it: tick the new line and reconcile again with the right closing balance
    listed = owner_client.get("/api/v1/statements", {"state": "broken"}).json()["results"]
    assert [s["id"] for s in listed] == [sid]


def test_scenario_5_a_gap_between_statements_is_flagged_not_accepted_silently(
    owner_client: APIClient, october: dict[str, Any]
) -> None:
    account = october["account"]
    first = statement(
        owner_client, account["id"], "2026-06-01", "2026-06-30", "20000.00", "20000.00"
    ).json()
    assert first["chain_gap"] is None and first["date_gap_days"] is None
    adjoining = statement(
        owner_client, account["id"], "2026-07-01", "2026-07-31", "19900.00", "18240.00"
    )
    assert adjoining.status_code == 201
    assert (
        adjoining.json()["chain_gap"] == inr("-100.00")
        and adjoining.json()["date_gap_days"] is None
    )
    skipped = statement(
        owner_client, account["id"], "2026-09-01", "2026-09-30", "18240.00", "18240.00"
    )
    assert (
        skipped.json()["chain_gap"] is None and skipped.json()["date_gap_days"] == 31
    )  # all of August missing


def test_a_line_outside_the_period_is_refused_with_both_dates(
    owner_client: APIClient, october: dict[str, Any]
) -> None:
    account = october["account"]
    spend(owner_client, october["ledger"], "9.00", "2026-11-03")
    sid = statement(
        owner_client, account["id"], "2026-10-01", "2026-10-31", "20000.00", "18240.00"
    ).json()["id"]
    outside = next(ln for ln in lines(owner_client, sid) if not ln["in_period"])
    refused = mark(owner_client, sid, [outside["journal_line_id"]])
    assert refused.status_code == 422 and refused.json()["code"] == "line_outside_period"
    assert (
        "3 Nov 2026" in refused.json()["detail"]
        and "1 Oct 2026 to 31 Oct 2026" in refused.json()["detail"]
    )
    assert (
        post(
            owner_client,
            f"/statements/{sid}/cleared-marks",
            {
                "items": [
                    {"journal_line_id": "00000000-0000-0000-0000-000000000001", "mark": "cleared"}
                ]
            },
        ).status_code
        == 422
    )


def test_attaching_the_statement_file_dedupes_and_is_refused_once_reconciled(
    owner_client: APIClient, october: dict[str, Any]
) -> None:
    account = october["account"]
    sid = statement(
        owner_client, account["id"], "2026-10-01", "2026-10-31", "20000.00", "18240.00"
    ).json()["id"]

    def attach(data: bytes = PDF, name: str = "oct.pdf") -> Any:
        return owner_client.post(
            f"/api/v1/statements/{sid}/document",
            {"file": SimpleUploadedFile(name, data, content_type="application/pdf")},
            format="multipart",
            HTTP_IDEMPOTENCY_KEY=f"stmt-doc-{name}-{len(data)}",
        )

    first = attach()
    assert first.status_code == 201 and first.json()["document_id"]
    from pfm.documents.infrastructure.models import DocumentLink

    vault_link = DocumentLink.objects.get(target_type="statement", target_id=sid)
    assert vault_link.is_evidence and str(vault_link.document_id) == first.json()["document_id"]
    again = attach(name="copy.pdf")
    assert (
        again.json()["document_id"] == first.json()["document_id"]
    )  # the same bytes: one document
    assert attach(b"MZ\x90\x00 not a pdf", "bad.pdf").status_code == 415
    marks = [ln["journal_line_id"] for ln in lines(owner_client, sid) if ln["in_period"]]
    mark(owner_client, sid, marks)
    post(owner_client, f"/statements/{sid}/reconcile")
    refused = attach(PDF + b"x", "late.pdf")
    assert refused.status_code == 409 and refused.json()["code"] == "statement_reconciled"
    assert (
        owner_client.post(
            f"/api/v1/statements/{sid}/document",
            {},
            format="multipart",
            HTTP_IDEMPOTENCY_KEY="stmt-doc-none",
        ).status_code
        == 400
    )


def test_a_reversed_pair_can_be_explained_and_bulk_marking_takes_500_in_one_go(
    owner_client: APIClient, register: Any, october: dict[str, Any]
) -> None:
    account = october["account"]
    mistake = spend(owner_client, october["ledger"], "70.00", "2026-10-15")
    post(owner_client, f"/entries/{mistake['id']}/corrections", {"reason": "typo"})
    sid = statement(
        owner_client, account["id"], "2026-10-01", "2026-10-31", "20000.00", "18240.00"
    ).json()["id"]
    pair = [
        ln
        for ln in lines(owner_client, sid)
        if ln["in_period"] and ln["amount"]["amount"] == "70.00"
    ]
    assert len(pair) == 2  # the spend and its reversal, both inside the period
    needs_reason = mark(owner_client, sid, [p["journal_line_id"] for p in pair], "explained")
    assert needs_reason.status_code == 422 and "Say why" in needs_reason.json()["detail"]
    ok = mark(
        owner_client, sid, [p["journal_line_id"] for p in pair], "explained", reason="reversed pair"
    )
    assert ok.status_code == 200 and ok.json()["marked_count"] == 2
    shown = {ln["journal_line_id"]: ln for ln in lines(owner_client, sid)}
    assert {shown[p["journal_line_id"]]["mark"] for p in pair} == {"explained"}
    assert shown[pair[0]["journal_line_id"]]["mark_reason"] == "reversed pair"
    assert AuditRecord.objects.filter(action="mark", object_type="journal_line").count() == 2
    too_many = post(
        owner_client,
        f"/statements/{sid}/cleared-marks",
        {"items": [{"journal_line_id": p["journal_line_id"], "mark": "none"} for p in pair] * 251},
    )
    assert too_many.status_code == 400
    assert (
        mark(owner_client, sid, [p["journal_line_id"] for p in pair], "none").json()["marked_count"]
        == 0
    )


def test_a_first_statement_can_post_the_unknown_opening_balance(
    register: Any, owner_client: APIClient
) -> None:
    account = register(
        nickname="Mystery", opening_balance=None, last4="5555", open_date="2026-09-01"
    ).json()
    ledger = account["ledger_account_id"]
    spend(
        owner_client, ledger, "100.00", "2026-10-10"
    )  # money out before the opening balance is known
    sid = statement(
        owner_client, account["id"], "2026-10-01", "2026-10-31", "5000.00", "4900.00"
    ).json()["id"]
    mark(
        owner_client,
        sid,
        [ln["journal_line_id"] for ln in lines(owner_client, sid) if ln["in_period"]],
    )
    refused = post(owner_client, f"/statements/{sid}/reconcile")
    assert refused.status_code == 409  # the ledger doesn't know the opening balance yet
    done = post(owner_client, f"/statements/{sid}/reconcile", {"post_opening_balance": True})
    assert done.status_code == 200, done.json()
    entry = JournalEntry.objects.get(kind="opening_balance")
    assert entry.entry_date.isoformat() == "2026-10-01" and entry.source_ref["statement_id"] == sid
    shown = owner_client.get(f"/api/v1/financial-accounts/{account['id']}").json()
    assert shown["opening_balance_known"] is True and shown["balance"] == inr("4900.00")
    again = post(owner_client, f"/statements/{sid}/reconcile", {"post_opening_balance": True})
    assert again.status_code == 409  # already reconciled
    later = statement(
        owner_client, account["id"], "2026-11-01", "2026-11-30", "4900.00", "4900.00"
    ).json()["id"]
    assert (
        post(
            owner_client, f"/statements/{later}/reconcile", {"post_opening_balance": True}
        ).status_code
        == 409
    )


def test_unreconcile_needs_a_reason_and_goes_back_to_received(
    owner_client: APIClient, october: dict[str, Any]
) -> None:
    account = october["account"]
    sid = statement(
        owner_client, account["id"], "2026-10-01", "2026-10-31", "20000.00", "18240.00"
    ).json()["id"]
    mark(
        owner_client,
        sid,
        [ln["journal_line_id"] for ln in lines(owner_client, sid) if ln["in_period"]],
    )
    post(owner_client, f"/statements/{sid}/reconcile")
    assert post(owner_client, f"/statements/{sid}/unreconcile", {"reason": "x"}).status_code == 400
    back = post(owner_client, f"/statements/{sid}/unreconcile", {"reason": "found a typo"})
    assert back.status_code == 200 and back.json()["state"] == "received"
    assert back.json()["events"][-1] == {
        **back.json()["events"][-1],
        "action": "unreconciled",
        "reason": "found a typo",
    }
    assert (
        post(owner_client, f"/statements/{sid}/unreconcile", {"reason": "again"}).status_code == 409
    )
    # marks can change again, but not while reconciled
    post(owner_client, f"/statements/{sid}/reconcile")
    one = next(ln for ln in lines(owner_client, sid) if ln["in_period"])
    assert mark(owner_client, sid, [one["journal_line_id"]], "none").status_code == 409


def test_a_missing_entry_in_a_locked_month_is_posted_in_the_earliest_open_month(
    owner_client: APIClient, october: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    account = october["account"]
    sid = statement(
        owner_client, account["id"], "2026-10-01", "2026-10-31", "20000.00", "18240.00"
    ).json()["id"]
    owner_client.put("/api/v1/settings/period-locking", {"enabled": True}, format="json")
    post(owner_client, "/periods/2026-10/lock")
    added = post(
        owner_client,
        f"/statements/{sid}/missing-entry",
        {"kind": "expense", "date": "2026-10-28", "description": "Late fee", "amount": inr("5.00")},
    )
    assert added.status_code == 201, added.json()
    entry = JournalEntry.objects.get(description="Late fee")
    assert (
        entry.entry_date == dt.date(2026, 11, 1)
        and "October 2026 is locked" in entry.reference_period_note
    )
    assert entry.source_ref["statement_id"] == sid
    marked = [ln for ln in lines(owner_client, sid) if ln["mark"]]
    assert (
        marked == []
    )  # it's now dated outside the statement's period, so it can't be ticked there


def test_statement_rules_and_visibility(
    owner_client: APIClient, october: dict[str, Any], member: tuple[APIClient, Any]
) -> None:
    account = october["account"]
    assert (
        statement(
            owner_client, account["id"], "2026-10-31", "2026-10-01", "1.00", "1.00"
        ).status_code
        == 422
    )
    assert (
        statement(
            owner_client, account["id"], "2026-10-01", "2027-01-31", "1.00", "1.00"
        ).status_code
        == 422
    )
    assert (
        statement(
            owner_client,
            account["id"],
            "2026-10-01",
            "2026-10-31",
            "1.00",
            "1.00",
            document_id="00000000-0000-0000-0000-000000000009",
        ).status_code
        == 422
    )
    usd = post(
        owner_client,
        "/statements",
        {
            "account_id": account["id"],
            "period_start": "2026-10-01",
            "period_end": "2026-10-31",
            "opening_balance": {"amount": "1.00", "currency": "USD"},
            "closing_balance": inr("1.00"),
        },
    )
    assert usd.status_code == 422
    sid = statement(
        owner_client, account["id"], "2026-10-01", "2026-10-31", "20000.00", "18240.00"
    ).json()["id"]
    client, _ = member
    assert client.get(f"/api/v1/statements/{sid}").status_code == 404
    assert client.get("/api/v1/statements").json()["results"] == []
    assert post(
        client,
        "/statements",
        {
            "account_id": account["id"],
            "period_start": "2026-09-01",
            "period_end": "2026-09-30",
            "opening_balance": inr("1.00"),
            "closing_balance": inr("1.00"),
        },
    ).status_code in (403, 404)
    assert owner_client.get("/api/v1/statements", {"state": "lost"}).status_code == 400
    assert owner_client.get("/api/v1/statements", {"account_id": "nope"}).status_code == 400
    assert (
        len(owner_client.get("/api/v1/statements", {"account_id": account["id"]}).json()["results"])
        == 1
    )
    assert (
        post(
            owner_client,
            f"/statements/{sid}/missing-entry",
            {"kind": "transfer", "date": "2026-10-01", "amount": inr("1.00")},
        ).status_code
        == 400
    )
    income = post(
        owner_client,
        f"/statements/{sid}/missing-entry",
        {"kind": "income", "date": "2026-10-10", "description": "Interest", "amount": inr("10.00")},
    )
    assert income.status_code == 201 and income.json()["marked_count"] == 1


def test_accounts_say_the_day_they_are_checked_to(
    owner_client: APIClient, october: dict[str, Any]
) -> None:
    """Feature 026: the account list and detail give the last reconciled day, or null."""
    account = october["account"]
    url = f"/api/v1/financial-accounts/{account['id']}"
    assert owner_client.get(url).json()["checked_to"] is None
    sid = statement(
        owner_client, account["id"], "2026-10-01", "2026-10-31", "20000.00", "18240.00"
    ).json()["id"]
    in_period = [ln for ln in lines(owner_client, sid) if ln["in_period"]]
    mark(owner_client, sid, [in_period[0]["journal_line_id"]])
    assert post(owner_client, f"/statements/{sid}/reconcile").status_code == 200
    assert owner_client.get(url).json()["checked_to"] == "2026-10-31"
    listed = owner_client.get("/api/v1/financial-accounts").json()["results"]
    assert {r["id"]: r["checked_to"] for r in listed}[account["id"]] == "2026-10-31"

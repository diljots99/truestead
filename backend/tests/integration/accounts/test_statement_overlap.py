"""T047: overlapping statements, superseding, concurrency, and the nightly drift check."""

from __future__ import annotations

from typing import Any

import pytest
from django.db import DatabaseError, connection, transaction
from rest_framework.test import APIClient

from pfm.accounts.application import break_detection
from pfm.accounts.infrastructure.models import Statement
from pfm.audit.infrastructure.models import AuditRecord
from pfm.ledger.infrastructure.models import JournalEntry
from tests.integration.accounts.conftest import inr, post

pytestmark = pytest.mark.django_db


def make(
    client: APIClient, account_id: str, start: str, end: str, closing: str = "100.00", **extra: Any
) -> Any:
    return post(
        client,
        "/statements",
        {
            "account_id": account_id,
            "period_start": start,
            "period_end": end,
            "opening_balance": inr("100.00"),
            "closing_balance": inr(closing),
            **extra,
        },
    )


@pytest.fixture
def account(register: Any) -> dict[str, Any]:
    return register(opening_balance=inr("100.00")).json()  # type: ignore[no-any-return]


def test_an_overlap_is_refused_naming_the_conflicting_statement(
    owner_client: APIClient, account: dict[str, Any]
) -> None:
    first = make(owner_client, account["id"], "2026-10-01", "2026-10-31").json()
    for start, end in (
        ("2026-10-15", "2026-11-15"),
        ("2026-09-15", "2026-10-01"),
        ("2026-10-31", "2026-10-31"),
        ("2026-09-01", "2026-11-30"),
    ):
        refused = make(owner_client, account["id"], start, end)
        assert refused.status_code == 409 and refused.json()["code"] == "statement_overlap", (
            start,
            end,
        )
        assert refused.json()["conflicting_statement_id"] == first["id"]
    assert (
        make(owner_client, account["id"], "2026-11-01", "2026-11-30").status_code == 201
    )  # adjoining is fine


def test_a_new_statement_can_supersede_the_old_one_in_the_same_transaction(
    owner_client: APIClient, account: dict[str, Any]
) -> None:
    old = make(owner_client, account["id"], "2026-10-01", "2026-10-31", "90.00").json()
    new = make(
        owner_client, account["id"], "2026-10-01", "2026-10-31", "95.00", supersedes_id=old["id"]
    )
    assert new.status_code == 201 and new.json()["supersedes_id"] == old["id"]
    replaced = owner_client.get(f"/api/v1/statements/{old['id']}").json()
    assert replaced["state"] == "superseded" and replaced["events"][-1]["action"] == "superseded"
    live = owner_client.get("/api/v1/statements", {"account_id": account["id"]}).json()["results"]
    assert {s["id"] for s in live if s["state"] != "superseded"} == {new.json()["id"]}
    assert AuditRecord.objects.filter(action="supersede", object_type="statement").count() == 1
    # superseding something already replaced, or an unknown statement, is refused
    assert (
        make(
            owner_client, account["id"], "2026-10-01", "2026-10-31", supersedes_id=old["id"]
        ).status_code
        == 422
    )
    unknown = make(
        owner_client,
        account["id"],
        "2026-09-01",
        "2026-10-31",
        supersedes_id="00000000-0000-0000-0000-000000000001",
    )
    assert unknown.status_code == 422
    # replacing one statement doesn't remove an overlap with a different one
    july = make(owner_client, account["id"], "2026-07-01", "2026-07-31").json()
    stranger = make(
        owner_client, account["id"], "2026-07-15", "2026-08-15", supersedes_id=new.json()["id"]
    )
    assert stranger.status_code == 409 and stranger.json()["conflicting_statement_id"] == july["id"]


def test_the_database_itself_refuses_an_overlap(
    owner_client: APIClient, account: dict[str, Any]
) -> None:
    make(owner_client, account["id"], "2026-10-01", "2026-10-31")
    row = Statement.objects.get()
    with pytest.raises(DatabaseError, match="statement_overlap"), transaction.atomic():
        Statement.objects.create(
            account_id=row.account_id,
            period_start=row.period_start,
            period_end=row.period_end,
            opening_balance=1,
            closing_balance=1,
            currency="INR",
            created_by="t",
        )


def test_the_overlap_check_takes_a_per_account_lock_so_concurrent_inserts_take_turns(
    owner_client: APIClient, account: dict[str, Any]
) -> None:
    """While one transaction has inserted a statement, another connection can't take the same
    account's lock, so a concurrent insert for that account waits for it and then sees the overlap.
    (Two committed transactions can't be shown here: fixtures live in this test's transaction.)"""
    import psycopg

    make(owner_client, account["id"], "2026-10-01", "2026-10-31")
    settings = connection.settings_dict
    with psycopg.connect(
        dbname=settings["NAME"],
        user=settings["USER"],
        password=settings["PASSWORD"],
        host=settings["HOST"],
        port=settings["PORT"],
        autocommit=False,
    ) as other:
        taken = other.execute(
            "SELECT pg_try_advisory_xact_lock(hashtextextended('statement:' || %s::text, 0))",
            [account["id"]],
        ).fetchone()
        assert taken == (False,)  # held by the first transaction until it commits
        free = other.execute(
            "SELECT pg_try_advisory_xact_lock("
            "hashtextextended('statement:' || gen_random_uuid()::text, 0))"
        ).fetchone()
        assert free == (True,)  # other accounts are not blocked


def test_the_nightly_check_flags_a_statement_whose_balance_changed_outside_the_event_path(
    owner_client: APIClient, account: dict[str, Any], household: Any
) -> None:
    sid = make(owner_client, account["id"], "2026-10-01", "2026-10-31", "100.00").json()["id"]
    post(owner_client, f"/statements/{sid}/reconcile")
    assert owner_client.get(f"/api/v1/statements/{sid}").json()["state"] == "reconciled"
    assert break_detection.verify_household() == 0  # nothing has changed
    # a posting that skips the event (inserted directly, as a bug or a restore might)
    from pfm.common import events
    from pfm.ledger.application import transactions
    from pfm.ledger.application.events import EntriesPosted

    saved = list(events._handlers[EntriesPosted])
    events.clear(EntriesPosted)
    try:
        post(
            owner_client,
            "/transactions",
            {
                "kind": "expense",
                "date": "2026-10-10",
                "description": "x",
                "amount": inr("1.00"),
                "from_account_id": account["ledger_account_id"],
            },
        )
    finally:
        for handler in saved:
            events.register(EntriesPosted, handler)
    assert (
        owner_client.get(f"/api/v1/statements/{sid}").json()["state"] == "reconciled"
    )  # the event never fired
    assert transactions is not None and JournalEntry.objects.count() == 2
    assert break_detection.verify_all_households() == 1
    shown = owner_client.get(f"/api/v1/statements/{sid}").json()
    assert shown["state"] == "broken" and shown["broken_by_entry_id"] is None
    assert shown["events"][-1]["reason"] == "The ledger balance changed outside a normal posting."
    assert break_detection.verify_all_households() == 0  # already flagged, nothing more to do


def test_the_celery_task_runs_the_check(household: Any) -> None:
    from pfm.accounts.infrastructure.tasks import verify_reconciled_statements

    assert verify_reconciled_statements() == 0

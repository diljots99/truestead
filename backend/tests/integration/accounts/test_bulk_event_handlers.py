"""The accounts subscribers to `EntriesPosted` give the same result for a collected batch."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.accounts.application import transfer_events
from pfm.common import events
from pfm.common.tenancy import current_tenant_id
from pfm.ledger.application import accounts_port
from pfm.ledger.application.events import EntriesPosted
from tests.integration.accounts.conftest import inr, post
from tests.integration.accounts.test_statement_overlap import make

pytestmark = pytest.mark.django_db


@pytest.fixture
def account(register: Any) -> dict[str, Any]:
    return register(opening_balance=inr("100.00")).json()  # type: ignore[no-any-return]


def spend(client: APIClient, account: dict[str, Any], date: str, text: str = "x") -> None:
    response = post(
        client,
        "/transactions",
        {
            "kind": "expense",
            "date": date,
            "description": text,
            "amount": inr("1.00"),
            "from_account_id": account["ledger_account_id"],
        },
    )
    assert response.status_code == 201, response.json()


def test_a_collected_posting_breaks_a_reconciled_statement_once(
    owner_client: APIClient, account: dict[str, Any]
) -> None:
    sid = make(owner_client, account["id"], "2026-10-01", "2026-10-31", "100.00").json()["id"]
    post(owner_client, f"/statements/{sid}/reconcile")
    with events.collect(EntriesPosted):
        spend(owner_client, account, "2026-10-10")
        spend(owner_client, account, "2026-10-11")  # the statement is already flagged
        spend(owner_client, account, "2026-11-20")  # outside every statement
        assert owner_client.get(f"/api/v1/statements/{sid}").json()["state"] == "reconciled"
    shown = owner_client.get(f"/api/v1/statements/{sid}").json()
    assert shown["state"] == "broken"
    assert [e["action"] for e in shown["events"]].count("broken") == 1


def test_references_in_a_collected_batch_are_read_and_a_batch_with_no_account_is_ignored(
    owner_client: APIClient, account: dict[str, Any]
) -> None:
    with events.collect(EntriesPosted):
        spend(owner_client, account, "2026-10-10", "UPI/DR/123456789012/Shop")
    from pfm.ledger.infrastructure.models import JournalEntry

    entry = JournalEntry.objects.get(description="UPI/DR/123456789012/Shop")
    assert accounts_port.references_for([entry.id])[entry.id]
    day = dt.date(2026, 10, 10)
    stranger = EntriesPosted(
        current_tenant_id(), uuid.uuid4(), "expense", day, ((uuid.uuid4(), day),)
    )
    transfer_events.on_entries_posted_batch([stranger])  # no tracked account: nothing to do

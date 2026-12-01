"""T096: a member sees and changes only linked accounts; hidden lines are redacted; every member
action is audited with their identity (FR-040a to FR-040c, SC-011)."""

from __future__ import annotations

from itertools import count
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.audit.infrastructure.models import AuditRecord
from pfm.ledger.infrastructure.models import LedgerAccount

pytestmark = pytest.mark.django_db
_keys = count(1)


def post(client: APIClient, url: str, body: dict[str, Any]) -> Any:
    return client.post(
        f"/api/v1{url}", body, format="json", HTTP_IDEMPOTENCY_KEY=f"mem-key-{next(_keys):012d}"
    )


def inr(amount: str) -> dict[str, str]:
    return {"amount": amount, "currency": "INR"}


def test_a_member_lists_only_the_accounts_linked_to_them(
    accounts: dict[str, Any], member: tuple[APIClient, Any]
) -> None:
    client, _ = member
    names = {a["name"] for a in client.get("/api/v1/ledger-accounts").json()["results"]}
    assert names == {"ICICI Card"}
    assert client.get(f"/api/v1/ledger-accounts/{accounts['hdfc'].id}").status_code == 404
    assert client.get(f"/api/v1/ledger-accounts/{accounts['icici'].id}").status_code == 200


def test_hidden_lines_are_redacted_server_side_and_a_transfer_awaits_the_owner(
    owner_client: APIClient, accounts: dict[str, Any], member: tuple[APIClient, Any]
) -> None:
    client, _ = member
    # the owner pays the member's card from HDFC: the member sees their side only
    paid = post(
        owner_client,
        "/transactions",
        {
            "kind": "card_payment",
            "date": "2026-11-05",
            "description": "Card bill",
            "amount": inr("500.00"),
            "from_account_id": str(accounts["hdfc"].id),
            "to_account_id": str(accounts["icici"].id),
        },
    ).json()
    seen = client.get(f"/api/v1/entries/{paid['id']}").json()
    labels = {ln["account_label"] for ln in seen["lines"]}
    assert labels == {"ICICI Card", "another household account"}
    hidden = next(ln for ln in seen["lines"] if ln["account_label"] == "another household account")
    assert hidden["account_id"] is None and hidden["category"] is None
    assert "HDFC" not in str(seen)
    # an entry on accounts the member can't see is not in their list or reachable by id
    secret = post(
        owner_client,
        "/transactions",
        {
            "kind": "expense",
            "date": "2026-11-05",
            "description": "Owner only",
            "amount": inr("10.00"),
            "from_account_id": str(accounts["hdfc"].id),
        },
    ).json()
    assert client.get(f"/api/v1/entries/{secret['id']}").status_code == 404
    assert secret["id"] not in {e["id"] for e in client.get("/api/v1/entries").json()["results"]}
    # the member's transfer to "another household account" waits for the owner to link it
    sent = post(
        client,
        "/transactions",
        {
            "kind": "transfer",
            "date": "2026-11-06",
            "description": "To the owner",
            "amount": inr("100.00"),
            "from_account_id": str(accounts["icici"].id),
        },
    ).json()
    assert sent["awaiting_counterpart"] is True
    assert {ln["account_label"] for ln in sent["lines"]} == {"ICICI Card", "Transfer in transit"}


def test_a_member_cannot_touch_the_owners_settings_or_other_accounts(
    accounts: dict[str, Any], member: tuple[APIClient, Any]
) -> None:
    client, _ = member
    assert (
        post(
            client,
            "/transactions",
            {
                "kind": "expense",
                "date": "2026-11-05",
                "description": "x",
                "amount": inr("1.00"),
                "from_account_id": str(accounts["hdfc"].id),
            },
        ).status_code
        == 404
    )
    assert client.get("/api/v1/reports/trial-balance", {"as_of": "2026-11-30"}).status_code == 403
    assert (
        client.patch(
            f"/api/v1/ledger-accounts/{accounts['icici'].id}", {"name": "x"}, format="json"
        ).status_code
        == 403
    )
    assert (
        post(
            client,
            "/ledger-accounts",
            {"code": "X", "name": "X", "type": "asset", "currency": "INR"},
        ).status_code
        == 403
    )
    assert (
        client.put("/api/v1/settings/period-locking", {"enabled": True}, format="json").status_code
        == 404
    )
    assert (
        post(
            client,
            f"/ledger-accounts/{accounts['icici'].id}/opening-balance",
            {"as_of": "2026-11-01", "amount": inr("1.00")},
        ).status_code
        == 404
    )


def test_every_member_action_is_audited_with_their_identity(
    accounts: dict[str, Any], member: tuple[APIClient, Any]
) -> None:
    client, membership = member
    entry = post(
        client,
        "/transactions",
        {
            "kind": "expense",
            "date": "2026-11-05",
            "description": "Fuel",
            "amount": inr("100.00"),
            "from_account_id": str(accounts["icici"].id),
        },
    ).json()
    client.put(f"/api/v1/entries/{entry['id']}/notes", {"text": "petrol"}, format="json")
    mine = str(membership.user_id)
    actions = set(AuditRecord.objects.filter(actor_id=mine).values_list("action", flat=True))
    assert {"post", "note"} <= actions
    assert not AuditRecord.objects.filter(actor_id=mine).exclude(actor_type="user").exists()
    assert LedgerAccount.objects.filter(id=accounts["icici"].id).exists()

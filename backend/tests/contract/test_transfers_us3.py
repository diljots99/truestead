"""T061: the transfer endpoints match contracts/openapi.yaml; creating POSTs need a key."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.accounts.application import transfers
from tests.contract.test_accounts_us1 import properties
from tests.integration.accounts.conftest import inr, post

pytestmark = pytest.mark.django_db


@pytest.fixture
def proposed(register: Any, owner_client: APIClient) -> dict[str, Any]:
    a = register(nickname="A", opening_balance=inr("500.00")).json()
    b = register(nickname="B", institution_code="SBI", last4="5678").json()
    for kind, key, ledger in (("expense", "from_account_id", a), ("income", "to_account_id", b)):
        sent = post(
            owner_client,
            "/transactions",
            {
                "kind": kind,
                "date": "2026-11-05",
                "description": "x",
                "amount": inr("100.00"),
                key: ledger["ledger_account_id"],
            },
        )
        assert sent.status_code == 201
    transfers.run_matching()
    return {"a": a, "b": b}


def test_proposal_and_match_shapes_match_the_contract(
    proposed: dict[str, Any], owner_client: APIClient
) -> None:
    page = owner_client.get("/api/v1/transfer-proposals").json()
    assert set(page) == {"next_cursor", "results"}
    [proposal] = page["results"]
    assert set(proposal) == properties("TransferProposal")
    assert set(proposal["outflow"]) == properties("TransferSide")
    match = post(owner_client, f"/transfer-proposals/{proposal['id']}/confirm").json()
    assert set(match) == properties("TransferMatch")
    listed = owner_client.get("/api/v1/transfer-matches").json()
    assert set(listed["results"][0]) == properties("TransferMatch")


def test_creating_calls_need_an_idempotency_key(
    proposed: dict[str, Any], owner_client: APIClient
) -> None:
    [proposal] = owner_client.get("/api/v1/transfer-proposals").json()["results"]
    for url, body in (
        (f"/api/v1/transfer-proposals/{proposal['id']}/confirm", {}),
        ("/api/v1/transfer-proposals/bulk-confirm", {"proposal_ids": [proposal["id"]]}),
        ("/api/v1/transfer-matches", {"outflow_entry_id": "x", "inflow_entry_id": "y"}),
        (f"/api/v1/outside-transfers/{proposal['outflow']['entry_id']}/classify", {"choice": "x"}),
        ("/api/v1/transfer-matches/00000000-0000-7000-8000-000000000000/unlink", {"reason": "abc"}),
    ):
        assert owner_client.post(url, body, format="json").status_code == 400, url


def test_refresh_dismiss_and_outside_transfers_follow_the_contract(
    proposed: dict[str, Any], owner_client: APIClient
) -> None:
    [proposal] = owner_client.get("/api/v1/transfer-proposals").json()["results"]
    assert post(owner_client, "/transfer-proposals/refresh").status_code == 202
    dismissed = post(owner_client, f"/transfer-proposals/{proposal['id']}/dismiss")
    assert dismissed.status_code == 200
    outside = owner_client.get("/api/v1/outside-transfers").json()
    assert set(outside) == {"next_cursor", "results"}


def test_the_settings_shape_matches_the_contract(owner_client: APIClient, household: Any) -> None:
    body = owner_client.get("/api/v1/settings/accounts").json()
    assert set(body) == properties("AccountSettings")
    assert body == {
        "transfer_window_days": 3,
        "fee_tolerance_amount": inr("500.00"),
        "fee_tolerance_pct": "1.00",
        "fx_tolerance_pct": "3.00",
    }

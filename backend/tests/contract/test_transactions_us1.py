"""T039: US1 endpoints exist in the contract and return the contract's shapes."""

from __future__ import annotations

from typing import Any

import pytest
from drf_spectacular.generators import SchemaGenerator

from tests.contract.test_schema import contract, normalise, operations

pytestmark = pytest.mark.django_db
US1 = {
    ("/transactions", "post"),
    ("/entries", "get"),
    ("/entries", "post"),
    ("/entries/{}", "get"),
    ("/entries/{}", "patch"),
    ("/entries/{}", "delete"),
    ("/entries/{}/post", "post"),
    ("/reports/trial-balance", "get"),
    ("/reports/category-totals", "get"),
    ("/categories", "get"),
    ("/categories", "post"),
    ("/categories/{}", "patch"),
}
ENTRY_KEYS = {
    "id",
    "state",
    "kind",
    "date",
    "description",
    "plain_summary",
    "lines",
    "status",
    "status_history",
    "source",
    "reverses_entry_id",
    "correction_group_id",
    "reference_period_note",
    "links",
    "awaiting_counterpart",
    "note",
    "attachments",
    "posted_at",
}
LINE_KEYS = {
    "line_no",
    "account_id",
    "account_label",
    "side",
    "amount",
    "original_amount",
    "category",
    "counterparty_person_id",
}


def test_us1_operations_are_served_and_in_the_contract() -> None:
    live = operations(SchemaGenerator().get_schema(request=None, public=True))
    assert live >= US1
    assert operations(contract()) >= US1


def test_entry_matches_the_contract_entry_schema(
    owner_client: Any, accounts: dict[str, Any]
) -> None:
    schema = contract()["components"]["schemas"]
    assert set(schema["Entry"]["properties"]) == ENTRY_KEYS
    assert set(schema["JournalLine"]["properties"]) == LINE_KEYS
    body = owner_client.post(
        "/api/v1/transactions",
        {
            "kind": "expense",
            "date": "2026-11-03",
            "amount": {"amount": "450.00", "currency": "INR"},
            "from_account_id": str(accounts["hdfc"].id),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="contract-key-00000001",
    ).json()
    assert set(body) == ENTRY_KEYS
    assert all(set(line) == LINE_KEYS for line in body["lines"])
    assert body["lines"][0]["amount"] == {"amount": "450.00", "currency": "INR"}


def test_reports_match_the_contract(owner_client: Any, household: Any) -> None:
    tb = owner_client.get("/api/v1/reports/trial-balance", {"as_of": "2026-11-30"}).json()
    assert set(tb) == {"as_of", "rows", "totals_by_currency"}
    totals = owner_client.get(
        "/api/v1/reports/category-totals", {"from": "2026-11-01", "to": "2026-11-30"}
    )
    assert totals.status_code == 200 and totals.json() == []
    assert normalise("/api/v1/reports/trial-balance") == "/reports/trial-balance"

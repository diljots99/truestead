"""T050: US2 endpoints exist in the contract and return the contract's shapes."""

from __future__ import annotations

from typing import Any

import pytest
from drf_spectacular.generators import SchemaGenerator

from tests.contract.test_schema import contract, operations

pytestmark = pytest.mark.django_db
US2 = {
    ("/entries/{}/corrections", "post"),
    ("/entries/{}/reclassifications", "post"),
    ("/entries/{}/audit", "get"),
    ("/category-tags", "post"),
}


def test_us2_operations_are_served_and_in_the_contract() -> None:
    live = operations(SchemaGenerator().get_schema(request=None, public=True))
    assert live >= US2
    assert operations(contract()) >= US2


def test_correction_and_audit_match_the_contract(
    owner_client: Any, accounts: dict[str, Any]
) -> None:
    schemas = contract()["components"]["schemas"]
    entry = owner_client.post(
        "/api/v1/transactions",
        {
            "kind": "expense",
            "date": "2026-11-03",
            "amount": {"amount": "450.00", "currency": "INR"},
            "from_account_id": str(accounts["hdfc"].id),
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="us2-contract-0000001",
    ).json()
    result = owner_client.post(
        f"/api/v1/entries/{entry['id']}/corrections",
        {"reason": "Wrong amount"},
        format="json",
        HTTP_IDEMPOTENCY_KEY="us2-contract-0000002",
    )
    assert result.status_code == 201
    assert set(result.json()) == set(schemas["CorrectionResult"]["properties"])
    audit = owner_client.get(f"/api/v1/entries/{entry['id']}/audit").json()
    assert set(audit) == set(schemas["AuditPage"]["properties"])
    record_keys = set(schemas["AuditPage"]["properties"]["results"]["items"]["properties"])
    assert all(set(row) == record_keys for row in audit["results"])

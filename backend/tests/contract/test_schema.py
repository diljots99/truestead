"""T038: the live OpenAPI schema must not drift from contracts/openapi.yaml.

Every path and method the API serves must exist in the contract (the contract is written first,
constitution VIII). Endpoints from later stories appear in the contract before they are built.
"""

from __future__ import annotations

from typing import Any

import pytest
import yaml  # type: ignore[import-untyped]
from django.conf import settings
from drf_spectacular.generators import SchemaGenerator

METHODS = {"get", "post", "put", "patch", "delete"}


def normalise(path: str) -> str:
    """'/api/v1/ledger-accounts/{account_id}' and '/ledger-accounts/{accountId}' compare equal."""
    import re

    path = path.removeprefix("/api/v1")
    return re.sub(r"\{[^}]+\}", "{}", path)


def contract(feature: str = "001-ledger-core") -> dict[str, Any]:
    path = settings.BASE_DIR.parent / "specs" / feature / "contracts" / "openapi.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def contract_operations() -> set[tuple[str, str]]:
    """Every operation promised by the F01, F02, F09, F03, F19 and F08 contracts together."""
    """Every operation promised by the F01, F02, F09, F03, F19 and F06 contracts together."""
    return (
        operations(contract("001-ledger-core"))
        | operations(contract("002-account-management"))
        | operations(contract("003-document-vault"))
        | operations(contract("004-statement-ingestion"))
        | operations(contract("005-categorisation-budgets"))
        | operations(contract("006-credit-cards"))
        | operations(contract("008-bills-obligations"))
        | operations(contract("009-investment-portfolio"))
        | operations(contract("007-loan-management"))
        | operations(contract("011-financial-reports"))
        | operations(contract("010-net-worth-dashboard"))
        | operations(contract("012-cash-flow-forecast"))
        | operations(contract("013-financial-health-score"))
        | operations(contract("016-tax-planner"))
        | operations(contract("015-emi-optimizer"))
        | operations(contract("014-financial-goals"))
        | operations(contract("019-property-management"))
        | operations(contract("017-asset-register-warranty"))
        | operations(contract("018-insurance-manager"))
        | operations(contract("020-credit-score-tracking"))
        | operations(contract("023-payroll-slips"))
        | operations(contract("024-counterparty-people"))
        | operations(contract("025-property-record-details"))
    )


def operations(spec: dict[str, Any]) -> set[tuple[str, str]]:
    return {(normalise(p), m) for p, item in spec["paths"].items() for m in item if m in METHODS}


def test_every_served_operation_is_in_the_contract() -> None:
    live = SchemaGenerator().get_schema(request=None, public=True)
    served = {op for op in operations(live) if not op[0].startswith("/schema")}
    missing = served - contract_operations()
    assert served, "no operations found"
    assert missing == set(), f"served but not in the contract: {sorted(missing)}"


@pytest.mark.parametrize(
    "path", ["/ledger-accounts", "/ledger-accounts/{}", "/ledger-accounts/{}/balance"]
)
def test_phase_two_endpoints_are_served(path: str) -> None:
    live = SchemaGenerator().get_schema(request=None, public=True)
    assert path in {normalise(p) for p in live["paths"]}

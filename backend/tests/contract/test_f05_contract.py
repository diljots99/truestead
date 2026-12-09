"""T032, T051, T064, T080, T101, T109, T119, T128: the F05 contract and the served API agree.

Every operation promised by `specs/005-categorisation-budgets/contracts/openapi.yaml` must be
served, and every F05 path served must be promised (the wider drift check lives in test_schema).
"""

from __future__ import annotations

import pytest
from drf_spectacular.generators import SchemaGenerator

from tests.contract.test_schema import contract, operations

F05_PREFIXES = (
    "/categorisation",
    "/triage",
    "/payees",
    "/budgets",
    "/budget-alerts",
    "/recurring-proposals",
    "/spending-alerts",
    "/insights",
    "/upi",
)

# Operations the contract lists that this build does not serve yet, each with the task that owns it.
NOT_YET_SERVED: set[tuple[str, str]] = set()


def served() -> set[tuple[str, str]]:
    return operations(SchemaGenerator().get_schema(request=None, public=True))


def promised() -> set[tuple[str, str]]:
    # 024 adds UPI ids, roles and associations to the payee endpoints
    return operations(contract("005-categorisation-budgets")) | operations(
        contract("024-counterparty-people")
    )


def test_every_promised_operation_is_served() -> None:
    missing = promised() - served() - NOT_YET_SERVED
    assert missing == set(), f"promised but not served: {sorted(missing)}"


def test_the_contract_does_not_promise_what_is_not_listed_as_pending() -> None:
    assert promised() >= NOT_YET_SERVED


@pytest.mark.parametrize("prefix", F05_PREFIXES)
def test_every_f05_path_served_is_promised(prefix: str) -> None:
    extra = {op for op in served() if op[0].startswith(prefix)} - promised()
    # Other features own some of these prefixes' siblings; only F05's own may not be extra.
    owned = {op for op in extra if op not in operations(contract("004-statement-ingestion"))}
    assert owned == set(), f"served but not promised by F05: {sorted(owned)}"

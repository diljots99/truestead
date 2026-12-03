"""T019: the cards API matches specs/006-credit-cards/contracts/openapi.yaml."""

from __future__ import annotations

import pytest
from drf_spectacular.generators import SchemaGenerator

from tests.contract.test_schema import contract, normalise, operations


def served_cards() -> set[tuple[str, str]]:
    live = SchemaGenerator().get_schema(request=None, public=True)
    return {op for op in operations(live) if op[0].startswith(("/cards", "/card-", "/emi-plans"))}


def test_every_cards_operation_served_is_promised_and_every_one_promised_is_served() -> None:
    promised = operations(contract("006-credit-cards"))
    served = served_cards()
    assert served - promised == set(), f"served but not promised: {sorted(served - promised)}"
    assert promised - served == set(), f"promised but not served: {sorted(promised - served)}"


@pytest.mark.parametrize("operation", sorted(operations(contract("006-credit-cards"))))
def test_no_operation_creates_a_payment(operation: tuple[str, str]) -> None:
    """FR-029: the platform never initiates a payment."""
    path, _ = operation
    assert "pay" not in normalise(path).replace("outside-payments", "")

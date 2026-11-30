"""T013: largest-remainder allocation sums exactly and flags the part with the extra paisa."""

from decimal import Decimal

import pytest

from pfm.common.money import Money
from pfm.ledger.domain.allocator import allocate


def test_hundred_rupees_in_three_parts() -> None:
    result = allocate(Money("100.00"), [Decimal(1)] * 3)
    assert [p.amount for p in result.parts] == [
        Decimal("33.33"),
        Decimal("33.33"),
        Decimal("33.34"),
    ]
    assert result.adjusted_index == 2


def test_exact_split_flags_nothing() -> None:
    result = allocate(Money("3200.00"), [Decimal(2500), Decimal(500), Decimal(200)])
    assert [p.amount for p in result.parts] == [
        Decimal("2500.00"),
        Decimal("500.00"),
        Decimal("200.00"),
    ]
    assert result.adjusted_index is None


def test_parts_always_sum_to_total() -> None:
    total = Money("1000.01")
    result = allocate(total, [Decimal(1), Decimal(2), Decimal(3), Decimal(7)])
    assert sum((p.amount for p in result.parts), Decimal(0)) == total.amount


@pytest.mark.parametrize("weights", [[], [Decimal(0)], [Decimal(-1), Decimal(2)]])
def test_invalid_weights(weights: list[Decimal]) -> None:
    with pytest.raises(ValueError):
        allocate(Money("10"), weights)

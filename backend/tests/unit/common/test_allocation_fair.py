"""The fair (largest-remainder) allocator used for owner shares."""

from decimal import Decimal

import pytest

from pfm.common.allocation import allocate_fairly
from pfm.common.money import Money

D = Decimal


def test_leftover_goes_to_the_biggest_remainders_not_all_to_the_last() -> None:
    result = allocate_fairly(Money("100.00"), [D(1)] * 6)  # 16.666...
    assert [p.as_string() for p in result.parts] == [
        "16.66",
        "16.66",
        "16.67",
        "16.67",
        "16.67",
        "16.67",
    ]
    assert result.adjusted_indexes == (2, 3, 4, 5)
    assert sum(p.amount for p in result.parts) == D("100.00")


def test_even_split_with_no_leftover_adjusts_nothing() -> None:
    result = allocate_fairly(Money("90.00"), [D(1)] * 3)
    assert result.adjusted_indexes == () and [p.as_string() for p in result.parts] == ["30.00"] * 3


def test_one_third_each_puts_the_paisa_on_the_last_part() -> None:
    result = allocate_fairly(Money("100.00"), [D(1)] * 3)
    assert [p.as_string() for p in result.parts] == ["33.33", "33.33", "33.34"]


def test_bad_weights_are_refused() -> None:
    with pytest.raises(ValueError, match="At least one"):
        allocate_fairly(Money("1.00"), [])
    with pytest.raises(ValueError, match="non-negative"):
        allocate_fairly(Money("1.00"), [D(0), D(0)])
    with pytest.raises(ValueError, match="non-negative"):
        allocate_fairly(Money("1.00"), [D(-1), D(2)])

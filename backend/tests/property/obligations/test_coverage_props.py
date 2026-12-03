"""T042: allocations always add up to the payment."""

from __future__ import annotations

from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pfm.obligations.domain.advance import allocate

pytestmark = pytest.mark.property


@given(
    total=st.integers(1, 10**9).map(lambda n: Decimal(n) / 100),
    periods=st.integers(2, 60),
    free=st.integers(0, 3),
)
def test_allocations_sum_to_the_payment(total, periods, free) -> None:
    free = min(free, periods - 1)
    parts = allocate(total, periods, offer_free_periods=free)
    assert len(parts) == periods
    assert sum(p.amount for p in parts) == total
    assert sum(1 for p in parts if p.is_free_period) == free
    assert all(p.amount >= 0 for p in parts)

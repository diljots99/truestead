"""T026: capacity never exceeds what the tiers allow, grows with available money, and spending
exactly the capacity never takes a forecast low point below its minimum."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pfm.optimizer.domain import capacity as cap
from tests.unit.optimizer import fakes as f

pytestmark = pytest.mark.property
money = st.integers(min_value=0, max_value=5_000_000)
point = st.tuples(st.integers(1, 80), money, st.integers(0, 300_000))


@settings(max_examples=60, deadline=None)
@given(available=money, extra=st.integers(0, 1_000_000), emergency=money, dues=money)
def test_capacity_is_monotone_in_available_money(
    available: int, extra: int, emergency: int, dues: int
) -> None:
    low = cap.capacity(
        f.snapshot(available=str(available), emergency=str(emergency), dues=str(dues))
    )
    high = cap.capacity(
        f.snapshot(available=str(available + extra), emergency=str(emergency), dues=str(dues))
    )
    assert Decimal(0) <= low.capacity <= high.capacity
    assert low.capacity <= max(low.tier_capacity, Decimal(0))


@settings(max_examples=60, deadline=None)
@given(available=money, points=st.lists(point, min_size=1, max_size=8))
def test_spending_the_capacity_keeps_every_low_point_above_its_minimum(
    available: int, points: list[tuple[int, int, int]]
) -> None:
    start = f.AS_OF
    path = tuple(
        (start + dt.timedelta(days=d), str(balance), str(minimum)) for d, balance, minimum in points
    )
    snap = f.snapshot(available=str(available), forecast=f.checked_forecast(*path))
    result = cap.capacity(snap)
    for day, balance, minimum in path:
        assert Decimal(balance) - result.capacity >= min(Decimal(minimum), Decimal(balance)) or (
            result.capacity == 0
        ), day

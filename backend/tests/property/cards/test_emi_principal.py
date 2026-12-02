from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pfm.cards.domain import emi

pytestmark = pytest.mark.property


@given(
    principal=st.integers(1000, 10**8).map(lambda n: Decimal(n) / 100),
    rate=st.integers(0, 4000).map(lambda n: Decimal(n) / 100),
    months=st.integers(1, 60),
)
def test_remaining_principal_never_negative_never_rises_and_ends_at_zero(principal, rate, months):
    rows = emi.schedule(principal, rate, months)
    previous = principal
    for row in rows:
        assert row.remaining_after >= 0
        assert row.remaining_after <= previous
        assert row.principal_part >= 0 and row.interest_part >= 0
        previous = row.remaining_after
    assert rows[-1].remaining_after == 0
    assert sum(r.principal_part for r in rows) == principal


@given(parts=st.lists(st.integers(0, 10**6).map(lambda n: Decimal(n) / 100), max_size=20))
def test_remaining_principal_helper_bounds(parts):
    start = Decimal("5000.00")
    seen = start
    for i in range(len(parts) + 1):
        now = emi.remaining_principal(start, parts[:i])
        assert 0 <= now <= seen
        seen = now

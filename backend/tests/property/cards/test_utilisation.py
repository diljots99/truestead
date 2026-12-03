from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pfm.cards.domain import utilisation as u

pytestmark = pytest.mark.property


@given(
    used=st.integers(-(10**7), 10**7).map(lambda n: Decimal(n) / 100),
    limit=st.none() | st.integers(0, 10**8).map(lambda n: Decimal(n) / 100),
)
def test_unknown_iff_limit_unknown_and_never_zero_percent_for_unknown(used, limit):
    x = u.utilisation(used, limit, Decimal(30))
    assert (x.state == "unknown") == (limit is None or limit <= 0)
    assert (x.percent is None) == (x.state == "unknown")


@given(a=st.integers(0, 10**6), b=st.integers(1, 10**6))
def test_overall_equals_sum_over_sum(a, b):
    items = [("x", u.utilisation(Decimal(a), Decimal(b), Decimal(30)))]
    o = u.overall(items)
    assert o.used == a and o.limit == b

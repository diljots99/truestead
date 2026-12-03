import pytest
from hypothesis import given
from hypothesis import strategies as st

from pfm.cards.domain import points

pytestmark = pytest.mark.property
n = st.integers(0, 10**6)


@given(opening=n, earned=n, redeemed=n, expired=n)
def test_a_chain_built_from_its_parts_balances(opening, earned, redeemed, expired):
    closing = opening + earned - redeemed - expired
    assert points.chain_ok(opening, earned, redeemed, expired, closing)
    assert not points.chain_ok(opening, earned, redeemed, expired, closing + 1)

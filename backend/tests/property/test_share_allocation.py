"""T029: for random share sets and balances, the parts add up exactly and each is within one
paisa of balance x pct / 100 (SC-006)."""

from __future__ import annotations

import itertools
import uuid
from decimal import ROUND_HALF_UP, Decimal

from hypothesis import given, settings
from hypothesis import strategies as st

from pfm.accounts.domain.shares import Share, allocate_balance, validate_shares
from pfm.common.money import Money

pytestmark = []


@st.composite
def share_sets(draw: st.DrawFn) -> list[Share]:
    n = draw(st.integers(min_value=1, max_value=6))
    # cut 100 into n parts of 6 decimal places; the last takes the remainder so the sum is exact
    cuts = sorted(draw(st.lists(st.integers(0, 100_000_000), min_size=n - 1, max_size=n - 1)))
    bounds = [0, *cuts, 100_000_000]
    parts = [Decimal(b - a) / Decimal(1_000_000) for a, b in itertools.pairwise(bounds)]
    if all(p == 0 for p in parts):
        parts[0] = Decimal(100)
    ids = [uuid.uuid4() for _ in parts]
    return [Share(i, p, p) for i, p in zip(ids, parts, strict=True)]


balances = st.decimals(min_value=Decimal("-9999999.99"), max_value=Decimal("9999999.99"), places=2)


@settings(max_examples=300, deadline=None)
@given(share_sets(), balances)
def test_parts_add_up_to_the_balance_and_stay_within_a_paisa_of_their_share(
    shares: list[Share], balance: Decimal
) -> None:
    validate_shares(shares)
    result = allocate_balance(Money(balance), shares, "responsibility")
    assert sum((m.amount for m in result.amounts.values()), Decimal(0)) == balance
    for share in shares:
        ideal = (balance * share.responsibility_pct / 100).quantize(Decimal("0.01"), ROUND_HALF_UP)
        assert abs(result.amounts[share.person_id].amount - ideal) <= Decimal("0.01")

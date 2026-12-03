"""T063: for any month the explanation parts sum to the change and check is zero."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from pfm.networth.domain.change_explanation import explain

money = st.integers(-(10**10), 10**10).map(lambda n: Decimal(n) / 100)


@given(
    money,
    money,
    money,
    money,
    st.lists(st.tuples(st.text(min_size=1, max_size=5), money), max_size=4),
)
def test_parts_sum_to_the_change(opening, closing, savings, inv, causes) -> None:  # type: ignore[no-untyped-def]
    got = explain(
        dt.date(2026, 10, 31), dt.date(2026, 11, 30), opening, closing, savings, inv, causes
    )
    assert got.check == 0
    assert got.change == closing - opening
    assert (
        got.net_savings + got.investment_value_change + sum(a for _, a in got.other_changes)
        == got.change
    )
    assert got.other_changes[-1][0] == "not_explained"

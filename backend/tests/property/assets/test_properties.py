"""Properties of the money core: depreciation, remaining, coverage and disposal arithmetic."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from hypothesis import given
from hypothesis import strategies as st

from pfm.assets.domain import capitalise, coverage, depreciation, disposal

amounts = st.decimals(min_value=Decimal("0.01"), max_value=Decimal("10000000"), places=2)
rates = st.decimals(min_value=Decimal("0"), max_value=Decimal("99.99"), places=2)
days = st.dates(min_value=dt.date(2015, 1, 1), max_value=dt.date(2035, 1, 1))


@given(amounts, rates, st.integers(0, 30))
def test_depreciation_never_increases_and_is_never_negative(
    cost: Decimal, rate: Decimal, years: int
) -> None:
    now = depreciation.depreciated_value(cost, rate, years)
    later = depreciation.depreciated_value(cost, rate, years + 1)
    assert now >= later >= 0
    assert now <= cost
    assert isinstance(now, Decimal) and now == now.quantize(Decimal("0.01"))


@given(amounts, st.lists(amounts, max_size=5))
def test_remaining_is_never_negative_and_never_above_the_line(
    line: Decimal, linked: list[Decimal]
) -> None:
    left = capitalise.capitalisable_remaining(line, linked)
    assert 0 <= left <= line


@given(st.lists(amounts, min_size=1, max_size=5))
def test_components_that_sum_to_cost_always_pass(parts: list[Decimal]) -> None:
    capitalise.check_components([("item_price", p) for p in parts], sum(parts, Decimal(0)))


@given(amounts, amounts, st.none() | amounts)
def test_disposal_figures_are_consistent(
    proceeds: Decimal, cost: Decimal, carried: Decimal | None
) -> None:
    f = disposal.figures(proceeds, cost, carried)
    assert f.ledger_result == proceeds - cost
    assert (f.gain_loss is None) == (carried is None)
    if carried is not None:
        assert f.gain_loss == proceeds - carried


@given(days, st.integers(0, 2000), st.integers(0, 400))
def test_coverage_is_monotone_in_the_date(start: dt.date, length: int, later: int) -> None:
    """Once a single cover has expired it never becomes covered again as the date moves on."""
    end = start + dt.timedelta(days=length)
    row = [coverage.CoverRow("manufacturer_warranty", "M", start, end)]
    first = coverage.coverage(row, end + dt.timedelta(days=1))
    after = coverage.coverage(row, end + dt.timedelta(days=1 + later))
    assert first.status == after.status == "expired"

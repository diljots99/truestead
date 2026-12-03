"""T051, T076, T105: properties of valuation, XIRR and allocation percentages."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from fractions import Fraction

from hypothesis import given, settings
from hypothesis import strategies as st

from pfm.investments.domain import allocation
from pfm.investments.domain import returns as rets
from pfm.investments.domain.cashflows import CashFlow
from pfm.investments.domain.valuation import PricePoint, StatedPoint, valuation
from tests.oracles import xirr_oracle

D = dt.date
money = st.decimals(min_value=Decimal("0.01"), max_value=Decimal("1000000"), places=2)
days = st.integers(min_value=0, max_value=1500).map(lambda n: D(2020, 1, 1) + dt.timedelta(days=n))


@given(
    qty=st.decimals(min_value=Decimal("0.001"), max_value=Decimal("10000"), places=3),
    prices=st.lists(st.tuples(days, money), max_size=5),
    as_of=days,
)
def test_valuation_is_repeatable_and_unvalued_is_never_zero(qty, prices, as_of):
    points = [PricePoint(d, p, "amfi") for d, p in prices]
    first = valuation(qty, points, [], as_of)
    assert valuation(qty, points, [], as_of) == first
    if not any(d <= as_of for d, _ in prices):
        assert first.amount is None
    else:
        assert first.amount is not None and first.amount >= 0


@given(qty=money, stated=money, as_of=days)
def test_a_statement_on_the_day_beats_a_price(qty, stated, as_of):
    point = StatedPoint(as_of, stated, "statement")
    prices = [PricePoint(as_of, Decimal(1), "amfi")]
    assert valuation(qty, prices, [point], as_of).amount == stated.quantize(Decimal("0.01"))


@given(
    st.dictionaries(st.sampled_from(["equity", "debt", "gold", "cash", "other"]), money, min_size=1)
)
def test_class_percentages_sum_to_exactly_one_hundred(values):
    pct = allocation.percentages(values)
    assert sum(pct.values()) == Decimal("100.00")
    assert all(v >= 0 for v in pct.values())


@settings(deadline=None)
@given(
    out=money,
    back=st.decimals(min_value=Decimal("1"), max_value=Decimal("3"), places=2),
    gap=st.integers(min_value=30, max_value=1000),
)
def test_xirr_agrees_with_the_exact_oracle(out, back, gap):
    start = D(2021, 1, 1)
    flows = [CashFlow(start, -out), CashFlow(start + dt.timedelta(days=gap), out * back)]
    got = rets.xirr(flows).rate
    want = xirr_oracle.xirr([(f.on, Fraction(f.amount)) for f in flows])
    if got is not None and want is not None:
        assert abs(float(got) - want) < 1e-6

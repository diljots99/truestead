"""Property tests: exactness, order independence and monotonic behaviour of the goal rules."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal as D

from hypothesis import given, settings
from hypothesis import strategies as st

from pfm.goals.domain import inflation, projection, required, waterfall

money = st.decimals(min_value=D("0"), max_value=D("5000000"), places=2)
rate = st.decimals(min_value=D("0"), max_value=D("0.2"), places=3)
DAY = dt.date(2026, 11, 30)
NOW = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)


@given(
    amounts=st.lists(st.integers(1, 5000), min_size=1, max_size=6),
    cover=st.integers(0, 20000),
    data=st.data(),
)
def test_waterfall_ignores_arrival_order_and_never_over_counts(
    amounts: list[int], cover: int, data: st.DataObject
) -> None:
    acct, member = uuid.UUID(int=1), uuid.UUID(int=2)
    claims = [
        waterfall.Claim(
            uuid.UUID(int=100 + i), uuid.UUID(int=200 + i), acct, member, D(a), i % 3 + 1, NOW
        )
        for i, a in enumerate(amounts)
    ]
    shuffled = data.draw(st.permutations(claims))
    first = waterfall.allocate(claims, {(acct, member): D(cover)})
    second = waterfall.allocate(list(shuffled), {(acct, member): D(cover)})
    assert first == second
    assert sum((c.counted or D(0) for c in first.values()), D(0)) <= D(cover)
    for claim in claims:
        got = first[claim.earmark_id]
        assert got.counted is not None and got.counted + (got.shortfall or D(0)) == claim.amount


@given(value=money, annual=rate, contribution=money)
@settings(max_examples=40, deadline=None)
def test_more_contribution_never_arrives_later(value: D, annual: D, contribution: D) -> None:
    sources = [projection.SimSource(value, annual)]
    target = D("2000000")
    slow = projection.simulate(sources, contribution, target, DAY, horizon=120)
    fast = projection.simulate(sources, contribution + D("1000"), target, DAY, horizon=120)
    if slow.months is not None:
        assert fast.months is not None and fast.months <= slow.months


@given(value=money, annual=rate)
@settings(max_examples=40, deadline=None)
def test_growth_never_slower_than_no_growth(value: D, annual: D) -> None:
    sources = [projection.SimSource(value, annual)]
    flat = projection.simulate(sources, D("5000"), D("1000000"), DAY, growth=False, horizon=120)
    grown = projection.simulate(sources, D("5000"), D("1000000"), DAY, horizon=120)
    if flat.months is not None:
        assert grown.months is not None and grown.months <= flat.months


@given(
    value=money, target=st.decimals(min_value=D("1"), max_value=D("5000000"), places=2),
    months=st.integers(1, 120),
    monthly=st.decimals(min_value=D("0"), max_value=D("0.02"), places=4),
)  # fmt: skip
@settings(max_examples=40, deadline=None)
def test_required_contribution_reaches_the_target(
    value: D, target: D, months: int, monthly: D
) -> None:
    sources = [projection.SimSource(value, D(0))]
    need = required.required_contribution(sources, target, months, monthly)
    assert need >= 0 and need == need.quantize(D("0.01"))
    if need > 0:
        have = projection.future_value(sources, months)
        annuity = ((1 + monthly) ** months - 1) / monthly if monthly else D(months)
        assert have + need * annuity >= target


@given(amount=money, annual=rate, months=st.integers(0, 240))
def test_inflation_target_never_below_todays_amount(amount: D, annual: D, months: int) -> None:
    out = inflation.future_target(amount, annual, months)
    assert out >= amount.quantize(D("0.01")) and out == out.quantize(D("0.01"))

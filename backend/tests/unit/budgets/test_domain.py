"""Budget domain: periods, roll-up, shares, rollover and the alert state machine (T081, T102)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pfm.budgets.domain import alerts, periods, rollover, rollup, shares
from pfm.budgets.domain.rollup import Node

D = dt.date


def test_period_starts_for_month_financial_year_and_calendar_year() -> None:
    assert periods.period_start("month", D(2026, 11, 17)) == D(2026, 11, 1)
    assert periods.period_start("fy", D(2026, 3, 31)) == D(2025, 4, 1)
    assert periods.period_start("fy", D(2026, 4, 1)) == D(2026, 4, 1)
    assert periods.period_start("year", D(2026, 8, 9)) == D(2026, 1, 1)
    with pytest.raises(ValueError):
        periods.period_start("week", D(2026, 1, 1))
    assert periods.is_start("fy", D(2026, 4, 1)) and not periods.is_start("fy", D(2026, 5, 1))


def test_next_previous_and_end() -> None:
    assert periods.next_start("month", D(2026, 12, 1)) == D(2027, 1, 1)
    assert periods.previous_start("month", D(2026, 1, 1)) == D(2025, 12, 1)
    assert periods.previous_start("month", D(2026, 5, 1)) == D(2026, 4, 1)
    assert periods.next_start("fy", D(2026, 4, 1)) == D(2027, 4, 1)
    assert periods.previous_start("year", D(2026, 1, 1)) == D(2025, 1, 1)
    assert periods.period_end("month", D(2026, 2, 1)) == D(2026, 2, 28)
    assert periods.period_end("fy", D(2026, 4, 1)) == D(2027, 3, 31)
    assert periods.months_back(D(2026, 2, 1), 3) == [D(2026, 1, 1), D(2025, 12, 1), D(2025, 11, 1)]


def tree() -> tuple[list[Node], dict[str, uuid.UUID]]:
    ids = {n: uuid.uuid4() for n in ("food", "dining", "delivery", "travel")}
    nodes = [
        Node(ids["food"], None),
        Node(ids["dining"], ids["food"]),
        Node(ids["delivery"], ids["food"]),
        Node(ids["travel"], None),
    ]
    return nodes, ids


def test_rollup_equals_sum_of_leaf_actuals_and_allocation_adds_up() -> None:
    nodes, ids = tree()
    actuals = {
        ids["dining"]: Decimal("300"),
        ids["delivery"]: Decimal("200"),
        ids["food"]: Decimal("50"),
    }
    rolled = rollup.rolled_actuals(nodes, actuals)
    assert rolled[ids["food"]] == Decimal("550") and rolled[ids["travel"]] == 0
    budgets = {ids["food"]: Decimal("1000"), ids["dining"]: Decimal("400")}
    allocation = rollup.allocation(nodes, budgets)
    allocated, unallocated = allocation[ids["food"]]
    assert allocated + unallocated == Decimal("1000") and allocated == Decimal("400")
    assert allocation[ids["dining"]] == (Decimal(0), Decimal("400"))


@given(st.lists(st.decimals(min_value=0, max_value=10**6, places=2), min_size=1, max_size=5))
def test_roll_up_is_always_the_sum_of_the_leaves(values: list[Decimal]) -> None:
    root = uuid.uuid4()
    kids = [uuid.uuid4() for _ in values]
    nodes = [Node(root, None), *[Node(k, root) for k in kids]]
    rolled = rollup.rolled_actuals(nodes, dict(zip(kids, values, strict=True)))
    assert rolled[root] == sum(values, Decimal(0))


@given(
    st.decimals(min_value=-(10**6), max_value=10**6, places=2),
    st.lists(st.integers(min_value=1, max_value=100), min_size=1, max_size=6),
)
def test_member_shares_add_up_to_the_paisa(actual: Decimal, weights: list[int]) -> None:
    people = {uuid.uuid4(): Decimal(w) for w in weights}
    out = shares.member_shares(actual, people)
    assert sum(out.values(), Decimal(0)) == actual


def test_member_shares_empty_weights() -> None:
    assert shares.member_shares(Decimal(10), {}) == {}
    assert shares.member_shares(Decimal(10), {uuid.uuid4(): Decimal(0)}) == {}


def test_rollover_chain_carries_gaps_reset_and_overspend_goes_negative() -> None:
    m = [D(2026, 8, 1), D(2026, 9, 1), D(2026, 10, 1), D(2026, 11, 1)]
    prev = {m[i]: (m[i - 1] if i else D(2026, 7, 1)) for i in range(4)}
    hist = [
        rollover.PeriodFigures(m[0], Decimal(1000), Decimal(800), True),  # +200
        rollover.PeriodFigures(m[1], Decimal(1000), Decimal(1500), True),  # 200+1000-1500 = -300
        rollover.PeriodFigures(m[2], None, Decimal(0), True),  # gap
        rollover.PeriodFigures(m[3], Decimal(1000), Decimal(0), True),
    ]
    carry = rollover.carry_in(hist, prev)
    assert carry[m[0]] == 0 and carry[m[1]] == 200 and carry[m[2]] == -300 and carry[m[3]] == 0
    off = [
        rollover.PeriodFigures(m[0], Decimal(1000), Decimal(800), False),
        rollover.PeriodFigures(m[1], Decimal(1000), Decimal(0), True),
    ]
    assert rollover.carry_in(off, prev)[m[1]] == 0
    assert rollover.available(Decimal(1000), Decimal(-300)) == 700


def test_alert_fires_once_per_crossing_and_rearms_below() -> None:
    amount = Decimal(1000)
    s = alerts.step("none", Decimal(500), amount)
    assert s == alerts.Step("none", None)
    s = alerts.step(s.state, Decimal(800), amount)
    assert s == alerts.Step("warned", "warn")
    assert alerts.step(s.state, Decimal(900), amount).fire is None
    s = alerts.step(s.state, Decimal(1100), amount)
    assert s == alerts.Step("over", "over")
    assert alerts.step(s.state, Decimal(1200), amount).fire is None
    s = alerts.step(s.state, Decimal(600), amount)  # fell back: re-armed
    assert s == alerts.Step("none", None)
    assert alerts.step(s.state, Decimal(850), amount).fire == "warn"
    assert alerts.level(Decimal(5), Decimal(0), 80, 100) == "none"
    assert alerts.step("none", Decimal(450), amount, warn_percent=40).fire == "warn"

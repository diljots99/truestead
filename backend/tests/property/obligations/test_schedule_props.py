"""T010: generated due dates strictly increase and clamp correctly."""

from __future__ import annotations

import datetime as dt

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pfm.obligations.domain.schedule import MONTH_STEPS, add_months, due_dates

pytestmark = pytest.mark.property

anchors = st.dates(min_value=dt.date(2020, 1, 1), max_value=dt.date(2035, 12, 31))


@settings(suppress_health_check=[HealthCheck.too_slow], deadline=None)
@given(
    kind=st.sampled_from(["weekly", "one_off", *MONTH_STEPS, "every_n_months"]),
    n=st.integers(1, 60),
    anchor=anchors,
    span=st.integers(0, 2000),
)
def test_dates_increase_and_stay_in_the_window(kind, n, anchor, span) -> None:
    start = anchor
    end = anchor + dt.timedelta(days=span)
    got = due_dates(kind, n if kind == "every_n_months" else None, anchor, start, end)
    assert got == sorted(set(got))
    assert all(start <= d <= end for d in got)
    if kind != "weekly":
        assert all(d.day <= anchor.day for d in got)  # clamped, never later than the anchor day


@settings(suppress_health_check=[HealthCheck.too_slow], deadline=None)
@given(anchor=anchors, months=st.integers(0, 240))
def test_add_months_keeps_the_anchor_day_or_the_month_end(anchor, months) -> None:
    moved = add_months(anchor, months)
    assert moved.day == anchor.day or (moved + dt.timedelta(days=1)).month != moved.month

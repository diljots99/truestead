"""T077: SC-004, a fully covered month is never reported as a gap and an uncovered one always is."""

from __future__ import annotations

import datetime as dt

from hypothesis import given, settings
from hypothesis import strategies as st

from pfm.accounts.domain import coverage as c

OPENED = dt.date(2026, 1, 1)
TODAY = dt.date(2026, 11, 20)


@st.composite
def layouts(draw: st.DrawFn) -> list[c.Span]:
    spans: list[c.Span] = []
    cursor = OPENED
    for n in range(draw(st.integers(0, 8))):
        cursor += dt.timedelta(days=draw(st.integers(0, 40)))  # a gap, possibly none
        length = draw(st.integers(1, 70))
        end = cursor + dt.timedelta(days=length - 1)
        spans.append(
            c.Span(cursor, end, draw(st.sampled_from(["reconciled", "received"])), f"s{n}")
        )
        cursor = end + dt.timedelta(days=1)
    return spans


@settings(max_examples=300, deadline=None)
@given(layouts())
def test_gap_states_match_the_days_actually_covered(spans: list[c.Span]) -> None:
    for month in c.classify(
        "2026-01", "2026-10", opened=OPENED, closed=None, spans=spans, today=TODAY, expected=True
    ):
        first, last = c.month_bounds(month.month)
        days = [first + dt.timedelta(days=n) for n in range((last - first).days + 1)]
        covered = [d for d in days if any(s.start <= d <= s.end for s in spans)]
        if not covered:
            assert month.state == "missing"
        elif len(covered) < len(days):
            assert month.state == "partial"
            flat = [
                d
                for a, b in month.uncovered_ranges
                for d in (a + dt.timedelta(days=n) for n in range((b - a).days + 1))
            ]
            assert sorted(flat) == [d for d in days if d not in covered]
        else:
            assert month.state in ("reconciled", "received_not_reconciled")
            assert month.uncovered_ranges == ()

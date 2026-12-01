"""T044: any back-dated posting breaks exactly the reconciled statements whose period it touches
(FR-016, SC-005). The rule is checked on the pure decision the break handler makes."""

from __future__ import annotations

import contextlib
import datetime as dt

from hypothesis import given, settings
from hypothesis import strategies as st

from pfm.accounts.domain.reconciliation import (
    RECONCILED,
    StatementRuleError,
    next_state,
    statements_broken_by,
)

D = dt.date
days = st.dates(min_value=D(2026, 1, 1), max_value=D(2026, 12, 31))


@st.composite
def layout(draw: st.DrawFn) -> list[tuple[dt.date, dt.date, str]]:
    """Non-overlapping monthly-ish statements in random states."""
    cuts = sorted(draw(st.lists(days, min_size=1, max_size=6, unique=True)))
    rows, start = [], D(2026, 1, 1)
    for end in cuts:
        if end < start:
            continue
        rows.append((start, end, draw(st.sampled_from(["received", "reconciled", "broken"]))))
        start = end + dt.timedelta(days=1)
    return rows


@settings(max_examples=300, deadline=None)
@given(layout(), days)
def test_a_posting_breaks_every_reconciled_statement_ending_on_or_after_its_date_and_no_other(
    rows: list[tuple[dt.date, dt.date, str]], posted: dt.date
) -> None:
    broken = statements_broken_by(rows, posted)
    for index, (start, end, state) in enumerate(rows):
        should = state == "reconciled" and end >= posted
        assert (index in broken) is should, (start, end, state, posted)
        if should:
            assert next_state("break", RECONCILED) == "broken"
    for index, (_, _, state) in enumerate(rows):
        if index not in broken:
            with contextlib.suppress(StatementRuleError):
                next_state("break", state)

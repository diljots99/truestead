"""Billing cycle: expected dates and a proposal from past statements (R11)."""

from __future__ import annotations

import calendar
import datetime as dt
import statistics
from dataclasses import dataclass


def clamp_day(year: int, month: int, day: int) -> dt.date:
    return dt.date(year, month, min(day, calendar.monthrange(year, month)[1]))


def next_statement_date(statement_day: int, after: dt.date) -> dt.date:
    """The first statement date strictly after `after`, the day clamped to the month's end."""
    this_month = clamp_day(after.year, after.month, statement_day)
    if this_month > after:
        return this_month
    year, month = (after.year + 1, 1) if after.month == 12 else (after.year, after.month + 1)
    return clamp_day(year, month, statement_day)


def expected_dates(statement_day: int, due_days: int, after: dt.date) -> tuple[dt.date, dt.date]:
    statement = next_statement_date(statement_day, after)
    return statement, statement + dt.timedelta(days=due_days)


@dataclass(frozen=True)
class CycleProposal:
    statement_day: int
    due_days: int


def propose(statements: list[tuple[dt.date, dt.date]]) -> CycleProposal | None:
    """From two or more (statement date, due date) pairs, when they agree. Never applied without
    the owner's confirmation."""
    if len(statements) < 2:
        return None
    day = max(s.day for s, _ in statements)
    if any(s != clamp_day(s.year, s.month, day) for s, _ in statements):
        return None
    gaps = [(d - s).days for s, d in statements]
    if max(gaps) - min(gaps) > 1 or not 1 <= round(statistics.median(gaps)) <= 60:
        return None
    return CycleProposal(day, round(statistics.median(gaps)))

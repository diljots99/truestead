"""Statement coverage by month (research R7). Pure: no database, nothing stored.

Day ranges from live statements are laid over the days the account is expected to have statements
for, and each calendar month is named by what is true of its days. A statement cycle that does not
follow calendar months (15 Oct to 14 Nov) leaves both months partly covered, and the uncovered day
ranges are reported.
"""

from __future__ import annotations

import calendar
import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass, field

RECONCILED = "reconciled"
RECEIVED = "received_not_reconciled"
BROKEN = "broken"
MISSING = "missing"
PARTIAL = "partial"
NOT_YET_DUE = "not_yet_due"
NOT_APPLICABLE = "not_applicable"

# the months that need the owner to fetch or finish something, oldest first in the overall list
GAP_STATES = frozenset({MISSING, PARTIAL, RECEIVED, BROKEN})


@dataclass(frozen=True)
class Span:
    """The days a live statement covers, and its state: reconciled, received or broken."""

    start: dt.date
    end: dt.date
    state: str
    statement_id: str = ""


@dataclass(frozen=True)
class MonthCoverage:
    month: str  # YYYY-MM
    state: str
    uncovered_ranges: tuple[tuple[dt.date, dt.date], ...] = ()
    statement_ids: tuple[str, ...] = field(default=())


def month_key(day: dt.date) -> str:
    return f"{day.year:04d}-{day.month:02d}"


def month_bounds(key: str) -> tuple[dt.date, dt.date]:
    year, month = int(key[:4]), int(key[5:7])
    return dt.date(year, month, 1), dt.date(year, month, calendar.monthrange(year, month)[1])


def add_months(key: str, count: int) -> str:
    index = int(key[:4]) * 12 + int(key[5:7]) - 1 + count
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def months_between(first: str, last: str) -> list[str]:
    """Every month key from `first` to `last`, inclusive (empty when `last` is earlier)."""
    out, key = [], first
    while key <= last:
        out.append(key)
        key = add_months(key, 1)
    return out


def _ranges(days: list[dt.date]) -> tuple[tuple[dt.date, dt.date], ...]:
    """Runs of consecutive days, as (first, last) pairs."""
    runs: list[tuple[dt.date, dt.date]] = []
    for day in days:
        if runs and (day - runs[-1][1]).days == 1:
            runs[-1] = (runs[-1][0], day)
        else:
            runs.append((day, day))
    return tuple(runs)


def classify_month(
    key: str,
    *,
    opened: dt.date,
    closed: dt.date | None,
    spans: Sequence[Span],
    today: dt.date,
    expected: bool,
) -> MonthCoverage:
    first, last = month_bounds(key)
    start = max(first, opened)
    end = min(last, closed) if closed is not None else last
    if start > end:
        return MonthCoverage(key, NOT_APPLICABLE)
    if key >= month_key(today):
        return MonthCoverage(key, NOT_YET_DUE)
    days = [start + dt.timedelta(days=n) for n in range((end - start).days + 1)]
    covering: dict[dt.date, Span] = {}
    for span in spans:
        for day in days:
            if span.start <= day <= span.end:
                covering[day] = span
    used = tuple(sorted({s.statement_id for s in covering.values() if s.statement_id}))
    states = {s.state for s in covering.values()}
    uncovered = [d for d in days if d not in covering]
    if BROKEN in states:
        return MonthCoverage(key, BROKEN, _ranges(uncovered), used)
    if not expected and uncovered:
        return MonthCoverage(key, NOT_APPLICABLE)
    if not covering:
        return MonthCoverage(key, MISSING, _ranges(uncovered))
    if uncovered:
        return MonthCoverage(key, PARTIAL, _ranges(uncovered), used)
    return MonthCoverage(key, RECONCILED if states == {"reconciled"} else RECEIVED, (), used)


def classify(
    first: str,
    last: str,
    *,
    opened: dt.date,
    closed: dt.date | None,
    spans: Sequence[Span],
    today: dt.date,
    expected: bool,
) -> list[MonthCoverage]:
    """Coverage of each month from `first` to `last` (month keys, inclusive)."""
    return [
        classify_month(k, opened=opened, closed=closed, spans=spans, today=today, expected=expected)
        for k in months_between(first, last)
    ]

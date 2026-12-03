"""Budget periods: month, financial year (April to March) and calendar year (research R12)."""

from __future__ import annotations

import datetime as dt

MONTH, FY, YEAR = "month", "fy", "year"
KINDS = (MONTH, FY, YEAR)


def period_start(kind: str, day: dt.date) -> dt.date:
    if kind == MONTH:
        return day.replace(day=1)
    if kind == FY:
        return dt.date(day.year if day.month >= 4 else day.year - 1, 4, 1)
    if kind == YEAR:
        return dt.date(day.year, 1, 1)
    raise ValueError(f"Unknown period kind {kind}")


def is_start(kind: str, day: dt.date) -> bool:
    return period_start(kind, day) == day


def next_start(kind: str, start: dt.date) -> dt.date:
    if kind == MONTH:
        return dt.date(start.year + (start.month == 12), start.month % 12 + 1, 1)
    return dt.date(start.year + 1, start.month, 1)


def previous_start(kind: str, start: dt.date) -> dt.date:
    if kind == MONTH:
        return dt.date(start.year - (start.month == 1), (start.month - 2) % 12 + 1, 1)
    return dt.date(start.year - 1, start.month, 1)


def period_end(kind: str, start: dt.date) -> dt.date:
    return next_start(kind, start) - dt.timedelta(days=1)


def months_back(start: dt.date, n: int) -> list[dt.date]:
    """The `n` month starts before `start`, nearest first."""
    out, cur = [], start
    for _ in range(n):
        cur = previous_start(MONTH, cur)
        out.append(cur)
    return out

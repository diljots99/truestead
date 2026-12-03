"""History points: month, quarter and year ends (US6, FR-016)."""

from __future__ import annotations

import calendar
import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

GRANULARITIES = ("month", "quarter", "year")


@dataclass(frozen=True)
class NetWorthPoint:
    period_end: dt.date
    assets: Decimal | None
    liabilities: Decimal | None
    net_worth: Decimal | None
    incomplete: bool
    incomplete_reason: str
    nothing_recorded: bool
    changed_since_viewed: bool = False


def month_end(year: int, month: int) -> dt.date:
    return dt.date(year, month, calendar.monthrange(year, month)[1])


def period_ends(first: dt.date, last: dt.date, granularity: str) -> list[dt.date]:
    """Month-end dates from `first` to `last` stepped by granularity; a final partial month is
    not a point. Quarter and year use the last month-end of the period."""
    if granularity not in GRANULARITIES:
        raise ValueError("Granularity is month, quarter or year.")
    step = {"month": 1, "quarter": 3, "year": 12}[granularity]
    ends: list[dt.date] = []
    y, m = first.year, first.month
    if granularity == "quarter":
        m = ((m - 1) // 3 + 1) * 3
    elif granularity == "year":
        m = 12
    while True:
        end = month_end(y, m)
        if end > last:
            break
        ends.append(end)
        index = y * 12 + (m - 1) + step
        y, m = index // 12, index % 12 + 1
    return ends

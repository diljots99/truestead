"""Comparison columns and month-by-month layouts (US5, research R6).

One grouped read per statement feeds every column, and the total column of a monthly layout is the
sum of the month columns, so it cannot disagree with the period report.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from pfm.reporting.domain.model import Column, Comparison, ReportParams
from pfm.reporting.domain.periods import Period, months_in, previous_period, same_period_last_year

MONTH_NAMES = (
    "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
)  # fmt: skip


def period_label(period: Period) -> str:
    return f"{period.start.isoformat()} to {period.end.isoformat()}"


def build_columns(params: ReportParams) -> list[Column]:
    period = params.period
    current = Column("current", period_label(period), period.start, period.end)
    if params.comparison is Comparison.NONE:
        return [current]
    if params.comparison is Comparison.MONTHLY:
        cols = [
            Column(
                f"{first.year:04d}-{first.month:02d}",
                f"{MONTH_NAMES[first.month - 1]} {first.year}",
                first,
                last,
            )
            for first, last in months_in(period)
        ]
        return [*cols, Column("total", "Total", period.start, period.end)]
    other = (
        previous_period(period)
        if params.comparison is Comparison.PREVIOUS_PERIOD
        else same_period_last_year(period)
    )
    return [current, Column("comparison", period_label(other), other.start, other.end)]


def overall_range(columns: Sequence[Column]) -> tuple[dt.date, dt.date]:
    starts = [c.start for c in columns if c.start]
    return min(starts), max(c.end for c in columns)


def column_index(columns: Sequence[Column], day: dt.date) -> list[int]:
    """Columns that include `day`. The `total` column is derived, never matched directly."""
    return [
        i for i, c in enumerate(columns) if c.key != "total" and c.start and c.start <= day <= c.end
    ]


def with_total(columns: Sequence[Column], values: list[Decimal]) -> list[Decimal]:
    """Fill the total column of a monthly layout with the sum of the month columns."""
    if columns and columns[-1].key == "total":
        values[-1] = sum(values[:-1], Decimal(0))
    return values


def change(comparison: Comparison, values: Sequence[Decimal | None]) -> dict[str, Any] | None:
    """Change from the comparison column to the current one, in rupees and percent."""
    if comparison not in (Comparison.PREVIOUS_PERIOD, Comparison.SAME_PERIOD_LAST_YEAR):
        return None
    now, before = values[0], values[1]
    if now is None or before is None:
        return {"amount": None, "percent": None}
    delta = now - before
    percent = None
    if before != 0:
        percent = (delta / abs(before) * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    return {"amount": f"{delta:.2f}", "percent": f"{percent:f}" if percent is not None else None}

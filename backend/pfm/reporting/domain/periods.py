"""Period resolution (data-model.md ReportParams.period, research R2).

The financial year runs 1 April to 31 March; `fy_quarter` Q1 is April to June. A period is to-date
when its end has not yet passed (US5-4): the report is stamped, never silently completed.
"""

from __future__ import annotations

import calendar
import datetime as dt
from dataclasses import dataclass
from enum import StrEnum


class PeriodError(ValueError):
    """The period is not valid; the message is plain words for the owner."""


class PeriodKind(StrEnum):
    MONTH = "month"
    QUARTER = "quarter"
    FY_QUARTER = "fy_quarter"
    FY = "fy"
    CALENDAR_YEAR = "calendar_year"
    CUSTOM = "custom"


@dataclass(frozen=True)
class Period:
    kind: PeriodKind
    start: dt.date
    end: dt.date

    def is_to_date(self, today: dt.date) -> bool:
        return self.end >= today

    def label(self) -> str:
        return f"{self.start.isoformat()} to {self.end.isoformat()}"


def _month_end(year: int, month: int) -> dt.date:
    return dt.date(year, month, calendar.monthrange(year, month)[1])


def _add_months(year: int, month: int, count: int) -> tuple[int, int]:
    index = year * 12 + (month - 1) + count
    return index // 12, index % 12 + 1


def fy_start_year(day: dt.date) -> int:
    return day.year if day.month >= 4 else day.year - 1


def resolve(
    kind: PeriodKind | str,
    anchor: dt.date | None = None,
    *,
    start: dt.date | None = None,
    end: dt.date | None = None,
) -> Period:
    """The period of `kind` that contains `anchor`; a custom period takes `start` and `end`."""
    try:
        kind = PeriodKind(kind)
    except ValueError as exc:
        raise PeriodError(f"{kind} isn't a period type.") from exc
    if kind is PeriodKind.CUSTOM:
        if start is None or end is None:
            raise PeriodError("A custom period needs a start and an end date.")
        if end < start:
            raise PeriodError("The end date can't be before the start date.")
        return Period(kind, start, end)
    if anchor is None:
        raise PeriodError("Pick a date inside the period.")
    if kind is PeriodKind.MONTH:
        return Period(kind, anchor.replace(day=1), _month_end(anchor.year, anchor.month))
    if kind is PeriodKind.QUARTER:
        first = (anchor.month - 1) // 3 * 3 + 1
        return Period(kind, dt.date(anchor.year, first, 1), _month_end(anchor.year, first + 2))
    if kind is PeriodKind.CALENDAR_YEAR:
        return Period(kind, dt.date(anchor.year, 1, 1), dt.date(anchor.year, 12, 31))
    fy_year = fy_start_year(anchor)
    if kind is PeriodKind.FY:
        return Period(kind, dt.date(fy_year, 4, 1), dt.date(fy_year + 1, 3, 31))
    offset = (anchor.year * 12 + anchor.month - 1) - (fy_year * 12 + 3)
    q_start = offset // 3 * 3
    sy, sm = _add_months(fy_year, 4, q_start)
    ey, em = _add_months(sy, sm, 2)
    return Period(kind, dt.date(sy, sm, 1), _month_end(ey, em))


def resolve_named(kind: str, year: int, index: int = 1) -> Period:
    """A period by name: `fy` 2025 is FY 2025-26; a month or quarter takes its number (1-based)."""
    try:
        which = PeriodKind(kind)
    except ValueError as exc:
        raise PeriodError(f"{kind} isn't a period type.") from exc
    limits = {PeriodKind.MONTH: 12, PeriodKind.QUARTER: 4, PeriodKind.FY_QUARTER: 4}
    if which in limits and not 1 <= index <= limits[which]:
        raise PeriodError(f"The number must be between 1 and {limits[which]}.")
    if which is PeriodKind.MONTH:
        return resolve(which, dt.date(year, index, 1))
    if which is PeriodKind.QUARTER:
        return resolve(which, dt.date(year, (index - 1) * 3 + 1, 1))
    if which is PeriodKind.FY_QUARTER:
        sy, sm = _add_months(year, 4, (index - 1) * 3)
        return resolve(which, dt.date(sy, sm, 1))
    if which is PeriodKind.FY:
        return resolve(which, dt.date(year, 4, 1))
    if which is PeriodKind.CALENDAR_YEAR:
        return resolve(which, dt.date(year, 1, 1))
    raise PeriodError("A custom period needs its own start and end dates.")


def named_label(period: Period) -> str:
    """ "FY 2025-26", "Q3 FY 2026-27", "Nov 2026", "Calendar 2026" or the date range."""
    if period.kind is PeriodKind.FY:
        return f"FY {period.start.year}-{str(period.start.year + 1)[2:]}"
    if period.kind is PeriodKind.FY_QUARTER:
        fy = fy_start_year(period.start)
        number = ((period.start.year * 12 + period.start.month - 1) - (fy * 12 + 3)) // 3 + 1
        return f"Q{number} FY {fy}-{str(fy + 1)[2:]}"
    if period.kind is PeriodKind.MONTH:
        return period.start.strftime("%b %Y")
    if period.kind is PeriodKind.CALENDAR_YEAR:
        return f"Calendar {period.start.year}"
    return period.label()


def validate(period: Period) -> Period:
    """A period of a named kind must be exactly that kind's span."""
    if period.end < period.start:
        raise PeriodError("The end date can't be before the start date.")
    if period.kind is PeriodKind.CUSTOM:
        return period
    if resolve(period.kind, period.start) != period:
        raise PeriodError(f"That isn't a whole {period.kind.value.replace('_', ' ')}.")
    return period


def months_in(period: Period) -> list[tuple[dt.date, dt.date]]:
    """The calendar months a period touches, each clipped to the period."""
    months: list[tuple[dt.date, dt.date]] = []
    year, month = period.start.year, period.start.month
    while dt.date(year, month, 1) <= period.end:
        first = max(dt.date(year, month, 1), period.start)
        last = min(_month_end(year, month), period.end)
        months.append((first, last))
        year, month = _add_months(year, month, 1)
    return months


def month_keys(period: Period) -> list[str]:
    return [f"{first.year:04d}-{first.month:02d}" for first, _ in months_in(period)]


def previous_period(period: Period) -> Period:
    """The period just before: a month for a month, a year for a year, equal length for custom."""
    if period.kind is PeriodKind.CUSTOM:
        length = (period.end - period.start).days + 1
        end = period.start - dt.timedelta(days=1)
        return Period(period.kind, end - dt.timedelta(days=length - 1), end)
    return resolve(period.kind, period.start - dt.timedelta(days=1))


def same_period_last_year(period: Period) -> Period:
    """The same dates a year earlier (29 February moves to 28 February)."""

    def shift(day: dt.date) -> dt.date:
        try:
            return day.replace(year=day.year - 1)
        except ValueError:
            return day.replace(year=day.year - 1, day=28)

    start, end = shift(period.start), shift(period.end)
    if period.end == _month_end(period.end.year, period.end.month):
        end = _month_end(end.year, end.month)
    return Period(period.kind, start, end)

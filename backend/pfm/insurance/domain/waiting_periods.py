"""Waiting-period end dates (research R7): computed, never stored."""

from __future__ import annotations

import calendar
import datetime as dt
from dataclasses import dataclass

from pfm.insurance.domain.types import RuleError


def add_months(day: dt.date, months: int) -> dt.date:
    """Calendar months later; the day clamps to the end of a shorter month (31 Jan + 1 month)."""
    index = day.year * 12 + (day.month - 1) + months
    year, month = divmod(index, 12)
    month += 1
    return dt.date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def end_date(start: dt.date, value: int, unit: str) -> dt.date:
    """The day the waiting period ends: start plus the duration."""
    if value <= 0:
        raise RuleError("A waiting period lasts at least one day, month or year.")
    if unit == "days":
        return start + dt.timedelta(days=value)
    if unit == "months":
        return add_months(start, value)
    if unit == "years":
        return add_months(start, value * 12)
    raise RuleError("A waiting period is counted in days, months or years.")


@dataclass(frozen=True)
class WaitingPeriodView:
    kind: str
    label: str | None
    person_id: object | None
    start: dt.date
    ends_on: dt.date
    running: bool
    basis: str  # "continuity_date" or "policy_start"


def view(
    *,
    kind: str,
    label: str | None,
    person_id: object | None,
    value: int,
    unit: str,
    original_start: dt.date,
    continuity_date: dt.date | None,
    today: dt.date,
) -> WaitingPeriodView:
    start = continuity_date or original_start
    ends = end_date(start, value, unit)
    return WaitingPeriodView(
        kind,
        label,
        person_id,
        start,
        ends,
        today < ends,
        "continuity_date" if continuity_date else "policy_start",
    )

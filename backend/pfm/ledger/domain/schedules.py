"""Schedule generation for recurring items (FR-024, research R11). Pure: dates in, dates out."""

from __future__ import annotations

import calendar
import datetime as dt
from dataclasses import dataclass

FREQUENCIES = ("weekly", "monthly", "quarterly", "yearly", "every_n_days", "every_n_months")
_MONTH_STEPS = {"monthly": 1, "quarterly": 3, "yearly": 12}


class ScheduleError(ValueError):
    """The schedule can't be generated as described."""


@dataclass(frozen=True)
class Schedule:
    frequency: str
    start_date: dt.date
    interval_n: int | None = None
    anchor_day: int | None = None  # day of the month ("due on the 5th") for month-based schedules
    end_date: dt.date | None = None
    occurrence_limit: int | None = None

    def validate(self) -> None:
        if self.frequency not in FREQUENCIES:
            raise ScheduleError(f"{self.frequency!r} is not a repeat pattern we know.")
        if self.frequency.startswith("every_n"):
            if self.interval_n is None or self.interval_n < 1:
                raise ScheduleError("Say how often it repeats, for example every 2 months.")
        elif self.interval_n is not None:
            raise ScheduleError("Only 'every N days' and 'every N months' take a number.")
        if self.anchor_day is not None:
            if self.frequency in ("weekly", "every_n_days"):
                raise ScheduleError("A due day of the month only applies to monthly patterns.")
            if not 1 <= self.anchor_day <= 31:
                raise ScheduleError("The due day must be between 1 and 31.")
        if self.end_date is not None and self.end_date < self.start_date:
            raise ScheduleError("The end date can't be before the start date.")
        if self.occurrence_limit is not None and self.occurrence_limit < 1:
            raise ScheduleError("The number of occurrences must be at least 1.")


def _month_start(start: dt.date, months: int) -> tuple[int, int]:
    index = start.year * 12 + (start.month - 1) + months
    return index // 12, index % 12 + 1


def _in_month(year: int, month: int, day: int) -> dt.date:
    """The due day, or the month's last day when the month is shorter (31st in February)."""
    return dt.date(year, month, min(day, calendar.monthrange(year, month)[1]))


def occurrences(
    schedule: Schedule, horizon_end: dt.date, after: dt.date | None = None
) -> list[dt.date]:
    """Every due date from the start up to `horizon_end`, optionally only those on or after `after`.

    The occurrence limit counts from the very first occurrence, so asking for later dates never
    lets a series run past its limit.
    """
    schedule.validate()
    found: list[dt.date] = []
    step_days = 7 if schedule.frequency == "weekly" else schedule.interval_n or 0
    months = (
        schedule.interval_n
        if schedule.frequency == "every_n_months"
        else _MONTH_STEPS.get(schedule.frequency, 0)
    ) or 0
    day = schedule.anchor_day or schedule.start_date.day
    last = min(filter(None, [schedule.end_date, horizon_end]))
    index = 0
    produced = 0
    while True:
        if months:
            year, month = _month_start(schedule.start_date, months * index)
            due = _in_month(year, month, day)
        else:
            due = schedule.start_date + dt.timedelta(days=step_days * index)
        index += 1
        if due < schedule.start_date:
            continue  # the due day this month came before the start date
        if due > last:
            return found
        produced += 1
        if after is None or due >= after:
            found.append(due)
        if schedule.occurrence_limit is not None and produced >= schedule.occurrence_limit:
            return found

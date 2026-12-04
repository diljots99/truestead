"""Calendar helpers for the forecast: month arithmetic, the Indian financial year, working days.

Working days (plan Q5): Sundays and the 2nd and 4th Saturdays are non-working. National and bank
holidays are a later shared reference dataset (T133), so suggestions say "assuming no bank holiday".
"""

from __future__ import annotations

import calendar
import datetime as dt

SATURDAY = 5
SUNDAY = 6


def days_in_month(year: int, month: int) -> int:
    return calendar.monthrange(year, month)[1]


def month_end(day: dt.date) -> dt.date:
    return day.replace(day=days_in_month(day.year, day.month))


def add_months(day: dt.date, months: int) -> dt.date:
    """Move by whole months, clamping to the month end (31 Jan + 1 month = 28 or 29 Feb)."""
    index = day.year * 12 + (day.month - 1) + months
    year, month = divmod(index, 12)
    month += 1
    return dt.date(year, month, min(day.day, days_in_month(year, month)))


def fy_start(day: dt.date) -> dt.date:
    """1 April of the Indian financial year that contains `day`."""
    return dt.date(day.year if day.month >= 4 else day.year - 1, 4, 1)


def fy_end(day: dt.date) -> dt.date:
    """31 March of the Indian financial year that contains `day`."""
    return dt.date(fy_start(day).year + 1, 3, 31)


def month_key(day: dt.date) -> str:
    return f"{day.year:04d}-{day.month:02d}"


def first_of_month(key: str) -> dt.date:
    year, month = key.split("-")
    return dt.date(int(year), int(month), 1)


def is_working_day(day: dt.date) -> bool:
    weekday = day.weekday()
    if weekday == SUNDAY:
        return False
    if weekday == SATURDAY:
        nth_saturday = (day.day - 1) // 7 + 1
        return nth_saturday not in (2, 4)
    return True


def minus_working_days(day: dt.date, count: int) -> dt.date:
    """The date `count` working days before `day` (the day itself need not be a working day)."""
    current = day
    remaining = count
    while remaining > 0:
        current -= dt.timedelta(days=1)
        if is_working_day(current):
            remaining -= 1
    return current


def within_window(day: dt.date, centre: dt.date, radius: int) -> bool:
    return abs((day - centre).days) <= radius


def each_day(start: dt.date, end: dt.date) -> list[dt.date]:
    """Every date from `start` to `end`, both included (empty if `end` is before `start`)."""
    return [start + dt.timedelta(days=i) for i in range((end - start).days + 1)]


def recurrence_dates(
    first: dt.date, recurrence: str, start: dt.date, end: dt.date, last: dt.date | None = None
) -> list[dt.date]:
    """Occurrences of a planned item between `start` and `end` (inclusive)."""
    stop = min(end, last) if last else end
    if recurrence == "one_off":
        return [first] if start <= first <= stop else []
    out: list[dt.date] = []
    step = 0
    while True:
        if recurrence == "weekly":
            current = first + dt.timedelta(weeks=step)
        else:
            months = {"monthly": 1, "quarterly": 3, "yearly": 12}[recurrence]
            current = add_months(first, months * step)
        if current > stop:
            return out
        if current >= start:
            out.append(current)
        step += 1

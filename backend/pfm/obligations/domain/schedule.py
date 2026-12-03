"""Due-date generation with the anchor day kept (data-model.md ObligationTerms.schedule_kind).

The anchor day is the day of the month of the first due date. A month shorter than the anchor day
clamps to its last day, and the following month goes back to the anchor day (31 Jan, 28 Feb,
31 Mar). Dates are computed from the anchor, never from the previous result, so clamping does not
drift.
"""

from __future__ import annotations

import calendar
import datetime as dt

MONTH_STEPS = {"monthly": 1, "quarterly": 3, "half_yearly": 6, "yearly": 12}
KINDS = ("one_off", "weekly", *MONTH_STEPS, "every_n_months")


def add_months(anchor: dt.date, months: int) -> dt.date:
    """`anchor` moved by whole months, keeping the anchor day or the month's last day."""
    index = anchor.year * 12 + (anchor.month - 1) + months
    year, month = divmod(index, 12)
    last = calendar.monthrange(year, month + 1)[1]
    return dt.date(year, month + 1, min(anchor.day, last))


def step_months(kind: str, interval_n: int | None) -> int | None:
    if kind in MONTH_STEPS:
        return MONTH_STEPS[kind]
    if kind == "every_n_months":
        if interval_n is None or not 1 <= interval_n <= 60:
            raise ValueError("every_n_months needs an interval of 1 to 60")
        return interval_n
    return None


def due_dates(
    kind: str, interval_n: int | None, anchor: dt.date, start: dt.date, end: dt.date
) -> list[dt.date]:
    """Every due date from `anchor` that falls in [start, end], in increasing order."""
    if kind not in KINDS:
        raise ValueError(f"Unknown schedule kind {kind}")
    if kind == "one_off":
        return [anchor] if start <= anchor <= end else []
    months = step_months(kind, interval_n)
    dates: list[dt.date] = []
    k = 0
    while True:
        due = anchor + dt.timedelta(weeks=k) if months is None else add_months(anchor, months * k)
        if due > end:
            return dates
        if due >= start:
            dates.append(due)
        k += 1

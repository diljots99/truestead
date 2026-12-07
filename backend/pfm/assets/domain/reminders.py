"""Reminder dates: lead days before a cover end, renewal or expiry date."""

from __future__ import annotations

import datetime as dt


def reminder_date(due: dt.date, lead_days: int) -> dt.date:
    return due - dt.timedelta(days=lead_days)


def is_due_window(due: dt.date, lead_days: int, start: dt.date, end: dt.date) -> bool:
    """True when the reminder date falls in [start, end]."""
    return start <= reminder_date(due, lead_days) <= end

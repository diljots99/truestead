"""Quiet hours: third-party messages wait until they end; in-app is never delayed (FR-015)."""

from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo


def in_quiet_hours(local: dt.time, start: dt.time, end: dt.time) -> bool:
    if start == end:
        return False
    if start < end:
        return start <= local < end
    return local >= start or local < end  # the window crosses midnight


def shift_out_of_quiet(
    at: dt.datetime, start: dt.time, end: dt.time, time_zone: str = "Asia/Kolkata"
) -> dt.datetime:
    """The first moment at or after `at` that is not inside quiet hours."""
    zone = ZoneInfo(time_zone)
    local = at.astimezone(zone)
    if not in_quiet_hours(local.timetz().replace(tzinfo=None), start, end):
        return at
    day = local.date()
    if start > end and local.time() >= start:
        day = day + dt.timedelta(days=1)  # evening: quiet ends tomorrow morning
    return dt.datetime.combine(day, end, tzinfo=zone).astimezone(at.tzinfo)

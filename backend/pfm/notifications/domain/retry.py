"""Retry schedule: 1, 5, 15, 45, 90, 180 minutes, no retry after 6 hours (FR-022, research R11)."""

from __future__ import annotations

import datetime as dt

RETRY_MINUTES = (1, 5, 15, 45, 90, 180)
MAX_WINDOW = dt.timedelta(hours=6)
PERMANENT_ERRORS = {"bot_blocked", "invalid_address", "unsubscribed"}
FAILING_NOTICE_AFTER = 3


def is_permanent(error_class: str) -> bool:
    return error_class in PERMANENT_ERRORS


def next_retry(
    attempt_no: int, first_attempt_at: dt.datetime, now: dt.datetime, error_class: str
) -> dt.datetime | None:
    """When to try again after attempt `attempt_no` failed, or None to stop."""
    if is_permanent(error_class) or attempt_no > len(RETRY_MINUTES):
        return None
    when = now + dt.timedelta(minutes=RETRY_MINUTES[attempt_no - 1])
    if when - first_attempt_at > MAX_WINDOW:
        return None
    return when

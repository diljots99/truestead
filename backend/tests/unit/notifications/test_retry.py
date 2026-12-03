"""T110: retry schedule and error classes."""

from __future__ import annotations

import datetime as dt

from pfm.notifications.domain.retry import RETRY_MINUTES, is_permanent, next_retry

T0 = dt.datetime(2026, 12, 1, 9, 0, tzinfo=dt.UTC)


def test_schedule_minutes() -> None:
    assert RETRY_MINUTES == (1, 5, 15, 45, 90, 180)
    now = T0
    for attempt, minutes in enumerate(RETRY_MINUTES, start=1):
        assert next_retry(attempt, T0, now, "timeout") == now + dt.timedelta(minutes=minutes)
    assert next_retry(7, T0, now, "timeout") is None


def test_permanent_errors_stop() -> None:
    assert is_permanent("bot_blocked") and not is_permanent("timeout")
    assert next_retry(1, T0, T0, "invalid_address") is None


def test_six_hour_cap() -> None:
    late = T0 + dt.timedelta(hours=5, minutes=59)
    assert next_retry(6, T0, late, "timeout") is None
    assert next_retry(1, T0, late, "timeout") is not None

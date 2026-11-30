"""Injectable clock so "today" is the household's today and tests can fix time (research R15)."""

from __future__ import annotations

import datetime as dt
from typing import Protocol
from zoneinfo import ZoneInfo


class Clock(Protocol):
    def now(self) -> dt.datetime: ...


class SystemClock:
    def now(self) -> dt.datetime:
        return dt.datetime.now(dt.UTC)


class FixedClock:
    def __init__(self, at: dt.datetime) -> None:
        if at.tzinfo is None:
            raise ValueError("FixedClock needs an aware datetime")
        self._at = at

    def now(self) -> dt.datetime:
        return self._at


_clock: Clock = SystemClock()


def get_clock() -> Clock:
    return _clock


def set_clock(clock: Clock) -> Clock:
    """Replace the clock (tests). Returns the previous one so it can be restored."""
    global _clock
    previous, _clock = _clock, clock
    return previous


def household_today(time_zone: str = "Asia/Kolkata", clock: Clock | None = None) -> dt.date:
    return (clock or _clock).now().astimezone(ZoneInfo(time_zone)).date()

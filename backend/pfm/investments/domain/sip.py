"""SIP detection and state (US8): a plan is a monthly instalment of one amount."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

TRANSITIONS = {
    "detected": {"active", "ended"},
    "active": {"paused", "ended"},
    "paused": {"active", "ended"},
    "ended": set(),
}


class SipStateError(ValueError):
    pass


def transition(current: str, new: str) -> str:
    if new not in TRANSITIONS.get(current, set()):
        raise SipStateError(f"A SIP cannot go from {current} to {new}.")
    return new


@dataclass(frozen=True)
class DetectedSip:
    amount: Decimal
    day_of_month: int
    start_date: dt.date
    instalments: int


def _month_index(day: dt.date) -> int:
    return day.year * 12 + day.month


def detect(instalments: list[tuple[dt.date, Decimal]], minimum: int = 3) -> DetectedSip | None:
    """Three or more instalments of one amount in consecutive months, each within three days of the
    same day of the month, make a detected plan. The owner confirms it; nothing is assumed."""
    ordered = sorted(instalments)
    best: list[tuple[dt.date, Decimal]] = []
    run: list[tuple[dt.date, Decimal]] = []
    for item in ordered:
        if run and (
            item[1] == run[-1][1]
            and _month_index(item[0]) - _month_index(run[-1][0]) == 1
            and abs(item[0].day - run[0][0].day) <= 3
        ):
            run.append(item)
        else:
            run = [item]
        if len(run) > len(best):
            best = list(run)
    if len(best) < minimum:
        return None
    return DetectedSip(best[0][1], best[0][0].day, best[0][0], len(best))


def made_and_missed(
    start: dt.date, end: dt.date, paid: list[dt.date]
) -> tuple[list[dt.date], list[tuple[int, int]]]:
    """Months from `start` to `end` with a payment, and (year, month) of those without."""
    paid_months = {(d.year, d.month) for d in paid}
    made: list[dt.date] = []
    missed: list[tuple[int, int]] = []
    index = _month_index(start)
    while index <= _month_index(end):
        year, month = divmod(index - 1, 12)
        key = (year, month + 1)
        match = [d for d in paid if (d.year, d.month) == key]
        if key in paid_months:
            made.append(min(match))
        else:
            missed.append(key)
        index += 1
    return made, missed

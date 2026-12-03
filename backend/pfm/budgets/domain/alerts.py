"""Budget alert state machine: one alert per crossing, re-armed after a fall (research R16)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

NONE, WARNED, OVER = "none", "warned", "over"


@dataclass(frozen=True)
class Step:
    state: str
    fire: str | None  # "warn" | "over" | None


def level(actual: Decimal, amount: Decimal, warn_percent: int, over_percent: int) -> str:
    if amount <= 0:
        return NONE
    pct = actual * 100 / amount
    if pct >= over_percent:
        return OVER
    if pct >= warn_percent:
        return WARNED
    return NONE


def step(
    state: str, actual: Decimal, amount: Decimal, warn_percent: int = 80, over_percent: int = 100
) -> Step:
    """Move from `state` given the new actual. Fires only on the way up; falling re-arms."""
    now = level(actual, amount, warn_percent, over_percent)
    rank = {NONE: 0, WARNED: 1, OVER: 2}
    if rank[now] > rank[state]:
        return Step(now, "over" if now == OVER else "warn")
    return Step(now, None)

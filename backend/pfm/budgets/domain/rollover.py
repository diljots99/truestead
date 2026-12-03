"""Rollover chain: unused budget carries into the next period, overspend carries as a negative."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class PeriodFigures:
    start: dt.date
    amount: Decimal | None  # None: no budget set for this period
    actual: Decimal
    rollover_on: bool


def carry_in(
    history: list[PeriodFigures], previous_of: dict[dt.date, dt.date]
) -> dict[dt.date, Decimal]:
    """Carry into each period. A gap (no budget) or a period with rollover off resets the carry."""
    by_start = {p.start: p for p in history}
    carry: dict[dt.date, Decimal] = {}
    for p in sorted(history, key=lambda x: x.start):
        before = by_start.get(previous_of.get(p.start, p.start))
        if before is None or before.amount is None or not before.rollover_on:
            carry[p.start] = Decimal(0)
        else:
            carry[p.start] = carry.get(before.start, Decimal(0)) + before.amount - before.actual
    return carry


def available(amount: Decimal, carry: Decimal) -> Decimal:
    return amount + carry

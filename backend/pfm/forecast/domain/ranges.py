"""Ranges (research R6): item bounds from their history, and the running band around the balance.

Each item has `low <= amount <= high`. The balance's low line uses the least inflow and the most
outflow, the high line the reverse. Because the deviations are summed over time, the band can only
widen with distance.
"""

from __future__ import annotations

import itertools
import statistics
from collections.abc import Sequence
from decimal import Decimal

from pfm.forecast.domain.model import ZERO, Projected, q2


def history_range(values: Sequence[Decimal], last: int = 3) -> tuple[Decimal, Decimal, Decimal]:
    """(typical, low, high) from the last few occurrences: median, minimum and maximum (Q11)."""
    recent = list(values)[-last:]
    if not recent:
        raise ValueError("a range needs at least one value")
    return q2(statistics.median(recent)), min(recent), max(recent)


def deltas(item: Projected) -> tuple[Decimal, Decimal, Decimal]:
    """Signed effect of one item on (expected, low line, high line) of its account's balance."""
    if item.direction == "in":
        return item.amount, item.low_amount, item.high_amount
    return -item.amount, -item.high_amount, -item.low_amount


def widening(low_line: Sequence[Decimal], high_line: Sequence[Decimal]) -> bool:
    """True when the band never narrows from one day to the next."""
    widths = [h - low for low, h in zip(low_line, high_line, strict=True)]
    return all(b >= a for a, b in itertools.pairwise(widths))


def scaled(part: Decimal, amount: Decimal, bound: Decimal) -> Decimal:
    """`part` of an item at its low or high bound: the part scales with the item's amount."""
    if amount == 0:
        return ZERO
    return part * bound / amount

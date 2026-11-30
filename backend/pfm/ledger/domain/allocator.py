"""Largest-remainder allocation of an amount into parts (research R5, split edge case)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal

from pfm.common.decimal_context import money_context, scale_for
from pfm.common.money import Money


@dataclass(frozen=True)
class Allocation:
    parts: tuple[Money, ...]
    adjusted_index: int | None  # which part carries the leftover minor units, if any


def allocate(total: Money, weights: list[Decimal]) -> Allocation:
    """Split `total` by `weights` so the parts sum exactly to the total.

    Each part is rounded down to the currency's minor unit; the leftover minor units go to the
    last part, which is reported so the UI can show which part carries the extra paisa.
    """
    if not weights:
        raise ValueError("At least one weight is required")
    if any(w < 0 for w in weights) or sum(weights) <= 0:
        raise ValueError("Weights must be non-negative and not all zero")
    unit = Decimal(1).scaleb(-scale_for(total.currency))
    with money_context():
        weight_sum = sum(weights)
        raw = [total.amount * w / weight_sum for w in weights]
        floored = [r.quantize(unit, rounding=ROUND_DOWN) for r in raw]
        leftover = total.amount - sum(floored)
    adjusted: int | None = None
    if leftover:
        floored[-1] += leftover
        adjusted = len(floored) - 1
    return Allocation(tuple(Money(p, total.currency) for p in floored), adjusted)

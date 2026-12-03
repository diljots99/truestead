"""Member shares of a household actual, rounded so they add up to the paisa (research R13)."""

from __future__ import annotations

import uuid
from decimal import Decimal

from pfm.common.allocation import allocate
from pfm.common.money import Money


def member_shares(
    actual: Decimal, weights: dict[uuid.UUID, Decimal], currency: str = "INR"
) -> dict[uuid.UUID, Decimal]:
    """Split `actual` across people by their weights; the leftover paisa goes to the last person."""
    if not weights or sum(weights.values()) <= 0:
        return {}
    people = sorted(weights, key=str)
    negative = actual < 0
    parts = allocate(Money(abs(actual), currency), [weights[p] for p in people]).parts
    return {p: (-m.amount if negative else m.amount) for p, m in zip(people, parts, strict=True)}

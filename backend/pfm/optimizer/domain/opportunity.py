"""The alternative return (research R9): what the same money could earn elsewhere, after tax."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from pfm.optimizer.domain.model import ONE, ZERO, AssetHolding, q6


def weighted_default(holdings: Sequence[AssetHolding], marginal: Decimal | None) -> Decimal | None:
    """Sum of weight x growth x (1 - marginal), weighted by what is held in each asset type.
    None (no alternative) without holdings, without a growth rate for any held type, or without a
    marginal rate to take tax at (Q6: the marginal rate applies to the whole return)."""
    known = [h for h in holdings if h.growth_rate is not None and h.amount > 0]
    total = sum((h.amount for h in known), start=ZERO)
    if total <= 0 or marginal is None:
        return None
    growth = sum((h.amount / total * (h.growth_rate or ZERO) for h in known), start=ZERO)
    return q6(growth * (ONE - marginal))

"""Inflation-adjusted targets (US5, research R5): amount x (1 + rate) ^ (months / 12)."""

from __future__ import annotations

from decimal import Decimal, localcontext

from pfm.goals.domain.types import ONE, ZERO, round_paisa

PRECISION = 34


def future_target(amount_today: Decimal, annual_rate: Decimal | None, months: int) -> Decimal:
    """The amount needed `months` from now, rounded half-up to the paisa. No rate: unchanged."""
    if annual_rate is None or annual_rate == ZERO or months <= 0:
        return round_paisa(amount_today)
    with localcontext() as ctx:
        ctx.prec = PRECISION
        factor = (Decimal(months) / Decimal(12) * (ONE + annual_rate).ln()).exp()
        return round_paisa(amount_today * factor)

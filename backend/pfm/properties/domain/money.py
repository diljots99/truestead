"""Rounding helpers for property money (data-model.md "Money": paise and 4-decimal rates)."""

from __future__ import annotations

from decimal import Decimal

from pfm.common.decimal_context import round_half_up

PAISE = 2
RATE_PLACES = 4
ZERO = Decimal("0.00")


def paise(value: Decimal) -> Decimal:
    """Round to whole paise, half up (a rent figure, a bill line, a late fee)."""
    return round_half_up(value, PAISE)


def rate4(value: Decimal) -> Decimal:
    """Round a unit rate to four decimals, half up (OQ-1)."""
    return round_half_up(value, RATE_PLACES)


def percent2(value: Decimal) -> Decimal:
    """Round a percentage to two decimals for display."""
    return round_half_up(value, 2)

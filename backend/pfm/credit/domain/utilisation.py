"""Utilisation and payment to threshold (research R16). Decimal only; no float."""

from __future__ import annotations

from collections.abc import Iterable
from decimal import ROUND_CEILING, Decimal

PAISA = Decimal("0.01")


def utilisation(balance: Decimal, limit: Decimal) -> Decimal | None:
    """Balance over limit, or None when the limit is unknown or zero."""
    if limit <= 0:
        return None
    return balance / limit


def payment_to_threshold(balance: Decimal, limit: Decimal, threshold: Decimal) -> Decimal:
    """The least payment, rounded up to the paisa, that brings utilisation to or below threshold."""
    needed = balance - limit * threshold
    if needed <= 0:
        return Decimal("0.00")
    return needed.quantize(PAISA, rounding=ROUND_CEILING)


def overall(pairs: Iterable[tuple[Decimal, Decimal]]) -> tuple[Decimal, Decimal] | None:
    """Total balance and total limit over revolving accounts with both figures known."""
    rows = list(pairs)
    if not rows:
        return None
    return sum((b for b, _ in rows), Decimal(0)), sum((lim for _, lim in rows), Decimal(0))

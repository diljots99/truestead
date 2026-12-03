"""Plain-text amounts for the API: two decimals when that loses nothing."""

from __future__ import annotations

from decimal import Decimal

PAISA = Decimal("0.01")


def amount(value: Decimal) -> str:
    value = Decimal(value)
    q = value.quantize(PAISA)
    return str(q) if q == value else str(value.normalize())


def money(value: Decimal | None, currency: str = "INR") -> dict[str, str] | None:
    return None if value is None else {"amount": amount(value), "currency": currency}

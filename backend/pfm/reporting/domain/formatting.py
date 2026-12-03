"""The one money formatter used by every screen and file (T010).

Rupees use Indian digit grouping (12,34,567.89). An unknown amount is shown as "Unknown", never
as zero. Account numbers are only ever shown masked.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

SYMBOLS = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£"}
UNKNOWN = "Unknown"


def group_indian(digits: str) -> str:
    """Group the integer digits as lakhs and crores: 1234567 becomes 12,34,567."""
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    parts: list[str] = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    parts.insert(0, head)
    return ",".join([*parts, tail])


def format_money(amount: Decimal | None, currency: str = "INR", *, symbol: bool = True) -> str:
    if amount is None:
        return UNKNOWN
    quantised = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    sign = "-" if quantised < 0 else ""
    whole, _, cents = f"{abs(quantised):f}".partition(".")
    grouped = group_indian(whole) if currency == "INR" else f"{int(whole):,}"
    prefix = SYMBOLS.get(currency, f"{currency} ") if symbol else ""
    return f"{sign}{prefix}{grouped}.{cents}"


def money_string(amount: Decimal | None) -> str | None:
    """The wire form: a fixed two-decimal string, or None for an unknown amount."""
    if amount is None:
        return None
    return f"{amount.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):f}"


def mask_number(value: str | None) -> str:
    """Show only the last four digits of an account number, whatever was passed in."""
    if not value:
        return ""
    digits = "".join(ch for ch in value if ch.isalnum())
    return "••••" + digits[-4:] if digits else ""


def format_percent(value: Decimal | None) -> str:
    if value is None:
        return "–"  # noqa: RUF001
    return f"{value.quantize(Decimal('0.1'), rounding=ROUND_HALF_UP):f}%"

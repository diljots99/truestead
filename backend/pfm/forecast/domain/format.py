"""Plain-language money text for assumptions and guidance (Indian digit grouping)."""

from __future__ import annotations

from decimal import Decimal

from pfm.forecast.domain.model import q2


def indian_group(whole: str) -> str:
    if len(whole) <= 3:
        return whole
    head, tail = whole[:-3], whole[-3:]
    parts: list[str] = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    parts.insert(0, head)
    return ",".join([*parts, tail])


def money_text(amount: Decimal, currency: str = "INR") -> str:
    value = q2(amount)
    sign = "-" if value < 0 else ""
    whole, _, frac = format(abs(value), "f").partition(".")
    text = indian_group(whole) + ("" if frac in ("", "00") else f".{frac}")
    return f"{sign}₹{text}" if currency == "INR" else f"{sign}{currency} {text}"

"""Annualised subscription cost, rounded half-up at the end (research R13)."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

TWO = Decimal("0.01")
PER_YEAR = {
    "weekly": Decimal(52),
    "monthly": Decimal(12),
    "quarterly": Decimal(4),
    "half_yearly": Decimal(2),
    "yearly": Decimal(1),
    "one_off": Decimal(1),
}


def periods_per_year(kind: str, interval_n: int | None) -> Decimal:
    if kind == "every_n_months":
        if not interval_n:
            raise ValueError("every_n_months needs an interval")
        return Decimal(12) / Decimal(interval_n)
    return PER_YEAR[kind]


def annualised(price: Decimal, kind: str, interval_n: int | None) -> Decimal:
    return (price * periods_per_year(kind, interval_n)).quantize(TWO, rounding=ROUND_HALF_UP)

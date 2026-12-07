"""Reducing-balance depreciation estimate, whole completed years, Decimal only (R11, OQ3).

value = cost x (1 - rate/100) ** completed_years, with an integer exponent, rounded half up to
2 places. The result is an estimate and is never stored or posted.
"""

from __future__ import annotations

import datetime as dt
from decimal import ROUND_HALF_UP, Decimal

HUNDRED = Decimal(100)


def completed_years(start: dt.date, on: dt.date) -> int:
    """Whole purchase anniversaries reached by `on` (never negative)."""
    if on < start:
        return 0
    years = on.year - start.year
    try:
        anniversary = start.replace(year=on.year)
    except ValueError:  # 29 February
        anniversary = start.replace(year=on.year, day=28)
    return years - (1 if on < anniversary else 0)


def depreciated_value(cost: Decimal, rate_pct: Decimal, years: int) -> Decimal:
    if cost < 0 or not (Decimal(0) <= rate_pct < HUNDRED) or years < 0:
        raise ValueError("cost, rate and years must be within range")
    factor = (HUNDRED - rate_pct) / HUNDRED
    return (cost * factor**years).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

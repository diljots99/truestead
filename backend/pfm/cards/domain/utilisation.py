"""Utilisation (R10). An unknown limit is Unknown, never 0%."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

PERCENT = Decimal("0.01")


@dataclass(frozen=True)
class Utilisation:
    used: Decimal
    limit: Decimal | None
    percent: Decimal | None  # display rounding only
    state: str  # unknown | within | over


def limit_on(versions: list[tuple[dt.date, Decimal | None]], day: dt.date) -> Decimal | None:
    """The limit of the latest version effective on `day`; None before any version or unknown."""
    current: Decimal | None = None
    for effective_from, amount in sorted(versions, key=lambda v: v[0]):
        if effective_from <= day:
            current = amount
    return current


def utilisation(used: Decimal, limit: Decimal | None, threshold_pct: Decimal) -> Utilisation:
    if limit is None or limit <= 0:
        return Utilisation(used, limit, None, "unknown")
    exact = used * 100 / limit
    state = "over" if exact > threshold_pct else "within"
    return Utilisation(used, limit, exact.quantize(PERCENT, rounding=ROUND_HALF_UP), state)


@dataclass(frozen=True)
class Overall:
    used: Decimal
    limit: Decimal
    percent: Decimal | None
    excluded: tuple[str, ...]


def overall(items: list[tuple[str, Utilisation]]) -> Overall:
    """Across the cards with a known limit; the others are named in `excluded`."""
    known = [(k, u) for k, u in items if u.state != "unknown"]
    used = sum((u.used for _, u in known), Decimal(0))
    limit = sum((u.limit or Decimal(0) for _, u in known), Decimal(0))
    percent = (used * 100 / limit).quantize(PERCENT, rounding=ROUND_HALF_UP) if limit > 0 else None
    return Overall(used, limit, percent, tuple(k for k, u in items if u.state == "unknown"))

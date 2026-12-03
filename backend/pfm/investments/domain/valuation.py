"""One valuation function for every view (research R7): precedence, "latest on or before",
staleness in working days, and rounding only at the final step."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

TWO_PLACES = Decimal("0.01")


def money2(value: Decimal) -> Decimal:
    """Round half up to the rupee's two places: the final step of a valuation (FR-004)."""
    return value.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


STALE_AFTER_WORKING_DAYS = 5

VERIFIED = "Verified"
DERIVED = "Derived"
INFERRED = "Inferred"
UNKNOWN = "Unknown"


@dataclass(frozen=True)
class PricePoint:
    price_date: dt.date
    price: Decimal
    source: str  # amfi, nse, bse, nps_trust, ...


@dataclass(frozen=True)
class StatedPoint:
    as_of: dt.date
    amount: Decimal
    kind: str  # statement | provider | owner_estimate
    basis_note: str | None = None


@dataclass(frozen=True)
class Valuation:
    amount: Decimal | None
    status: str
    source: str | None = None
    value_date: dt.date | None = None
    stale: bool = False
    note: str = ""

    @property
    def known(self) -> bool:
        return self.amount is not None


UNVALUED = Valuation(None, UNKNOWN, note="No price or stated value is available.")


def is_weekday(day: dt.date) -> bool:
    return day.weekday() < 5


def working_days_between(
    start: dt.date, end: dt.date, is_working_day: Callable[[dt.date], bool] = is_weekday
) -> int:
    """Working days in (start, end]."""
    return sum(
        1
        for offset in range(1, max((end - start).days, 0) + 1)
        if is_working_day(start + dt.timedelta(days=offset))
    )


_TIE = {"statement": 0, "provider": 0, "official": 1, "owner_estimate": 2}


def valuation(
    quantity: Decimal | None,
    prices: Sequence[PricePoint],
    stated: Sequence[StatedPoint],
    as_of: dt.date,
    is_working_day: Callable[[dt.date], bool] = is_weekday,
    stale_after: int = STALE_AFTER_WORKING_DAYS,
) -> Valuation:
    """Statement-stated value dated exactly `as_of` wins; otherwise the newest source on or before
    `as_of`, ties broken statement > official price > owner estimate."""
    candidates: list[tuple[dt.date, int, Valuation]] = []
    for point in stated:
        if point.as_of > as_of:
            continue
        verified = point.kind in ("statement", "provider")
        found = Valuation(
            money2(point.amount),
            VERIFIED if verified else INFERRED,
            "owner estimate" if not verified else point.kind,
            point.as_of,
            note=point.basis_note or "",
        )
        if verified and point.as_of == as_of:
            return found
        candidates.append((point.as_of, _TIE[point.kind], found))
    if quantity is not None:
        for price in prices:
            if price.price_date > as_of:
                continue
            candidates.append(
                (
                    price.price_date,
                    _TIE["official"],
                    Valuation(
                        money2(quantity * price.price),
                        DERIVED,
                        price.source,
                        price.price_date,
                    ),
                )
            )
    if not candidates:
        return UNVALUED
    day = max(c[0] for c in candidates)
    best = min((c for c in candidates if c[0] == day), key=lambda c: c[1])[2]
    stale = working_days_between(best.value_date or day, as_of, is_working_day) > stale_after
    return Valuation(best.amount, best.status, best.source, best.value_date, stale, best.note)

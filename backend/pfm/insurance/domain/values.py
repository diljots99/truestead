"""Stated values (research R10): the latest value with its date, or Unknown."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from pfm.insurance.domain.waiting_periods import add_months


@dataclass(frozen=True)
class Stated:
    amount: Decimal
    as_of_date: dt.date
    kind: str
    source: str


@dataclass(frozen=True)
class ValueView:
    amount: Decimal | None
    as_of_date: dt.date | None
    stale: bool
    cost: Decimal | None
    difference: Decimal | None
    status: str  # "known" | "unknown"


def latest(values: list[Stated], on_or_before: dt.date | None = None) -> Stated | None:
    pool = [v for v in values if on_or_before is None or v.as_of_date <= on_or_before]
    return max(pool, key=lambda v: v.as_of_date) if pool else None


def is_stale(as_of_date: dt.date, today: dt.date, stale_months: int = 15) -> bool:
    return today > add_months(as_of_date, stale_months)


def view(
    values: list[Stated], cost: Decimal | None, today: dt.date, stale_months: int = 15
) -> ValueView:
    found = latest(values, today)
    if found is None:
        return ValueView(None, None, False, cost, None, "unknown")
    diff = None if cost is None else found.amount - cost
    return ValueView(
        found.amount,
        found.as_of_date,
        is_stale(found.as_of_date, today, stale_months),
        cost,
        diff,
        "known",
    )

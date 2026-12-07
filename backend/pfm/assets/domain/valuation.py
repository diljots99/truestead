"""Current value: the latest stated valuation, else a depreciation estimate, else unknown.

Unknown is never zero and never cost (FR-013). Every figure carries its method, source and date.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from pfm.assets.domain.depreciation import completed_years, depreciated_value


@dataclass(frozen=True)
class StatedValue:
    value: Decimal
    method: str  # owner_valuation | owner_market_quote | assistant_estimate
    source: str
    value_date: dt.date
    created_order: int = 0


@dataclass(frozen=True)
class CurrentValue:
    value: Decimal | None
    method: str  # a stated method, "depreciation_estimate" or "unknown"
    source: str
    value_date: dt.date | None
    stale: bool
    reason: str = ""

    @property
    def known(self) -> bool:
        return self.value is not None


def months_between(start: dt.date, end: dt.date) -> int:
    months = (end.year - start.year) * 12 + end.month - start.month
    return months - (1 if end.day < start.day else 0)


def current_value(
    valuations: Iterable[StatedValue],
    *,
    on: dt.date,
    cost: Decimal | None,
    purchase_date: dt.date | None,
    rate_pct: Decimal | None,
    stale_months: int = 12,
) -> CurrentValue:
    usable = [v for v in valuations if v.value_date <= on]
    if usable:
        latest = max(usable, key=lambda v: (v.value_date, v.created_order))
        gap = months_between(latest.value_date, on)
        stale = gap > stale_months or (gap == stale_months and on.day > latest.value_date.day)
        return CurrentValue(latest.value, latest.method, latest.source, latest.value_date, stale)
    if cost is None or cost <= 0:
        return CurrentValue(None, "unknown", "", None, False, "No cost recorded.")
    if purchase_date is None:
        return CurrentValue(None, "unknown", "", None, False, "The purchase date is unknown.")
    if rate_pct is None:
        return CurrentValue(
            None, "unknown", "", None, False, "No yearly rate for this kind of asset."
        )
    years = completed_years(purchase_date, on)
    value = depreciated_value(cost, rate_pct, years)
    return CurrentValue(
        value, "depreciation_estimate", f"{rate_pct}% a year, {years} whole years", on, False
    )

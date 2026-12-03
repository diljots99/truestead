"""How current the figures are: stale accounts and the "complete to" date (US3, FR-008)."""

from __future__ import annotations

import calendar
import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass

from pfm.common.networth_contract import ValuedItem

DEFAULT_STALE_AFTER_DAYS = 35


@dataclass(frozen=True)
class StaleAccount:
    item_id: str
    label: str
    last_reconciled_through: dt.date | None
    reason: str  # no_recent_statement | missing_month
    coverage_link: str


@dataclass(frozen=True)
class Freshness:
    as_of: dt.date
    complete_to: dt.date | None
    stale_accounts: list[StaleAccount]
    stale_after_days: int


def _is_statement_based(item: ValuedItem) -> bool:
    return item.last_reconciled_through is not None or bool(item.missing_months)


def _month_end(month: str) -> dt.date:
    year, mon = int(month[:4]), int(month[5:7])
    return dt.date(year, mon, calendar.monthrange(year, mon)[1])


def _month_before(day: dt.date) -> dt.date:
    return day.replace(day=1) - dt.timedelta(days=1)


def freshness(
    items: Sequence[ValuedItem], as_of: dt.date, stale_after_days: int = DEFAULT_STALE_AFTER_DAYS
) -> Freshness:
    """An account is stale when its latest reconciled statement is older than the threshold or a
    month is missing. Accounts that do not use statements are never stale. `complete_to` is the
    end of the last month before the earliest missing one, or the last full month when none."""
    based = [i for i in items if _is_statement_based(i)]
    stale: list[StaleAccount] = []
    for item in based:
        if item.missing_months:
            reason = "missing_month"
        elif (as_of - item.last_reconciled_through).days > stale_after_days:  # type: ignore[operator]
            reason = "no_recent_statement"
        else:
            continue
        stale.append(
            StaleAccount(
                str(item.item_id), item.label, item.last_reconciled_through, reason, item.fix_link
            )
        )
    stale.sort(key=lambda s: (s.label.lower(), s.item_id))
    complete_to: dt.date | None = None
    if based:
        missing = sorted(m for i in based for m in i.missing_months)
        last_full = _month_before(as_of)
        complete_to = _month_before(_month_end(missing[0]).replace(day=1)) if missing else last_full
    return Freshness(as_of, complete_to, stale, stale_after_days)

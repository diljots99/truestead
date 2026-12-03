"""Low-balance rule for auto-debits (FR-026, SC-007, OQ-4, OQ-11).

Sums the autopay amounts due on or before the date and compares them with the latest ledger
balance. An unknown amount uses the mandate maximum, then the estimate, else it is left out and
counted. A balance more than seven days old is labelled possibly out of date; a stale balance
that looks sufficient still warns once, with that note.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

STALE_AFTER = dt.timedelta(days=7)


@dataclass(frozen=True)
class AutopayItem:
    amount: Decimal | None
    mandate_max: Decimal | None = None
    estimate: Decimal | None = None


@dataclass(frozen=True)
class Check:
    total: Decimal
    unknown_count: int
    shortfall: Decimal
    stale: bool
    balance_unknown: bool
    warn: bool


def amount_used(item: AutopayItem) -> Decimal | None:
    if item.amount is not None:
        return item.amount
    return item.mandate_max if item.mandate_max is not None else item.estimate


def check(
    items: list[AutopayItem],
    balance: Decimal | None,
    balance_as_of: dt.date | None,
    today: dt.date,
) -> Check:
    used = [amount_used(i) for i in items]
    total = sum((u for u in used if u is not None), Decimal(0))
    unknown = sum(1 for u in used if u is None)
    stale = balance_as_of is None or today - balance_as_of > STALE_AFTER
    if balance is None:
        return Check(total, unknown, Decimal(0), stale, True, False)
    shortfall = max(total - balance, Decimal(0))
    warn = total > 0 and (shortfall > 0 or stale)
    return Check(total, unknown, shortfall, stale, False, warn)

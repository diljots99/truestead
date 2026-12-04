"""Foreign-currency handling (decision Q5).

Balance sheet items convert at the report-date rate (the most recent earlier rate when none is
published that day); the rate date is always shown in a note. Revaluation is reported under "other
movements". With no rate the value is Unknown, never zero.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from decimal import Decimal

from pfm.reporting.domain.model import Note
from pfm.reporting.domain.ports import AccountInfo, FxRates, LegRow

BASE = "INR"


def to_inr(
    amount: Decimal, currency: str, on: dt.date, fx: FxRates
) -> tuple[Decimal | None, dt.date | None]:
    """(rupee value, rate date). INR is its own value; a missing rate gives (None, None)."""
    if currency == BASE:
        return amount, None
    found = fx.rate(currency, on)
    if found is None:
        return None, None
    return amount * found.rate, found.rate_date


def rate_note(account: AccountInfo, rate_date: dt.date | None, on: dt.date) -> Note | None:
    if rate_date is None:
        return None
    return Note(
        "fx_rate_date",
        "info",
        f"{account.name} is converted at the {account.currency} rate of {rate_date.isoformat()} "
        f"(report date {on.isoformat()}).",
        (f"account:{account.id}",),
    )


def revaluation(
    accounts: Sequence[AccountInfo],
    open_balances: dict[uuid.UUID, Decimal],
    legs: Sequence[LegRow],
    start: dt.date,
    end: dt.date,
    fx: FxRates,
) -> Decimal | None:
    """Rupee gain or loss from rate moves on foreign accounts over an interval.

    open balance * (closing rate - opening rate) + each posting * (closing rate - rate that day).
    Returns None when a needed rate is missing (the movement then can't be proved).
    """
    foreign = {a.id: a for a in accounts if a.currency != BASE}
    if not foreign:
        return Decimal(0)
    opening_day = start - dt.timedelta(days=1)
    total = Decimal(0)
    sign = {a.id: (1 if a.ledger_type == "asset" else -1) for a in foreign.values()}
    for account_id, account in foreign.items():
        close = fx.rate(account.currency, end)
        before = fx.rate(account.currency, opening_day)
        if close is None or before is None:
            return None
        total += (
            sign[account_id]
            * open_balances.get(account_id, Decimal(0))
            * (close.rate - before.rate)
        )
    for leg in legs:
        if leg.ledger_account_id not in foreign:
            continue
        account = foreign[leg.ledger_account_id]
        close = fx.rate(account.currency, end)
        then = fx.rate(account.currency, leg.on)
        if close is None or then is None:
            return None
        total += sign[account.id] * leg.net_debit * (close.rate - then.rate)
    return total

"""Private-loan interest and repayment guidance (research R19). Suggestions, never obligations."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pfm.loans.domain.values import HUNDRED, add_months, paisa

AHEAD = "ahead"
ON_TRACK = "on_track"
BEHIND = "behind"
NO_TARGET = "no_target"


def accrued_interest(
    balance: Decimal, annual_rate: Decimal | None, kind: str | None, since: dt.date, until: dt.date
) -> Decimal | None:
    """Interest owed between two dates. None when the rate or kind is not agreed (Unknown, not
    zero). Simple is balance x rate x days / 365; compound adds whole months at the monthly rate."""
    if annual_rate is None or kind is None:
        return None
    days = max((until - since).days, 0)
    if kind == "simple":
        return paisa(balance * annual_rate / HUNDRED * days / 365)
    months = 0
    while add_months(since, months + 1) <= until:
        months += 1
    grown = balance * (1 + annual_rate / (HUNDRED * 12)) ** months
    rest = (until - add_months(since, months)).days
    grown += grown * annual_rate / HUNDRED * rest / 365
    return paisa(grown - balance)


def instalment_suggestion(outstanding: Decimal, today: dt.date, target: dt.date) -> Decimal | None:
    """An even monthly amount to be clear by the target date; None without a future target."""
    if target <= today:
        return None
    months = 0
    while add_months(today, months + 1) <= target:
        months += 1
    months = max(months, 1)
    return paisa(outstanding / months)


def progress_state(
    repaid: Decimal, original: Decimal, start: dt.date, target: dt.date | None, today: dt.date
) -> str:
    """Compare the share repaid with the share of time elapsed."""
    if target is None or target <= start or original <= 0:
        return NO_TARGET
    time_share = Decimal(max((today - start).days, 0)) / Decimal((target - start).days)
    paid_share = repaid / original
    if paid_share > time_share + Decimal("0.05"):
        return AHEAD
    if paid_share < time_share - Decimal("0.05"):
        return BEHIND
    return ON_TRACK

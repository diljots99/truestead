"""Liquidity tiers and available-after-dues (US4, data-model "Kinds" and LiquidityPosition)."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum

from pfm.common.networth_contract import Due, Kind, Side, ValuedItem

DUES_WINDOW_DAYS = 30


class Tier(StrEnum):
    IMMEDIATE = "immediately_available"
    NOTICE = "accessible_with_notice"
    LOCKED = "locked"
    NONE = "none"


_IMMEDIATE = {Kind.BANK_ACCOUNT, Kind.CASH, Kind.WALLET}
_NOTICE = {Kind.FIXED_DEPOSIT, Kind.RECURRING_DEPOSIT, Kind.LIQUID_FUND}
_LOCKED = {Kind.EPF, Kind.PPF, Kind.NPS}
_GOLD = {Kind.GOLD_PHYSICAL, Kind.GOLD_DIGITAL, Kind.SILVER}


def tier_of(item: ValuedItem, as_of: dt.date) -> Tier:
    """Which tier an asset sits in on a date. Liabilities are in none."""
    if item.side is Side.LIABILITY:
        return Tier.NONE
    kind = item.kind
    if kind in _IMMEDIATE:
        return Tier.IMMEDIATE
    if kind in _NOTICE:
        return Tier.NOTICE
    if kind in _LOCKED:
        return Tier.LOCKED
    if kind is Kind.SGB:
        return (
            Tier.LOCKED if item.maturity_date is None or item.maturity_date > as_of else Tier.NONE
        )
    if kind in _GOLD and item.pledged:
        return Tier.LOCKED
    return Tier.NONE


@dataclass(frozen=True)
class TierTotal:
    amount: Decimal = Decimal(0)
    item_count: int = 0
    unknown_count: int = 0


@dataclass(frozen=True)
class LiquidityPosition:
    immediately_available: TierTotal
    accessible_with_notice: TierTotal
    locked: TierTotal
    dues: list[Due] = field(default_factory=list)
    dues_total: Decimal = Decimal(0)
    dues_unknown: list[Due] = field(default_factory=list)
    available_after_dues: Decimal = Decimal(0)
    unbilled_card_note: Decimal | None = None


def liquidity(
    items: Sequence[ValuedItem],
    dues: Sequence[Due],
    as_of: dt.date,
    basis: str,
    person: uuid.UUID | None,
) -> LiquidityPosition:
    """Unknown items are left out and counted, as in net worth (Q8). Dues are the next 30 days."""
    amounts = {Tier.IMMEDIATE: Decimal(0), Tier.NOTICE: Decimal(0), Tier.LOCKED: Decimal(0)}
    counts = {t: 0 for t in amounts}
    unknown = {t: 0 for t in amounts}
    unbilled: Decimal | None = None
    for item in items:
        if item.kind is Kind.CARD_UNBILLED and item.involves(person):
            amount = item.amount_for(basis, person)
            if amount is not None:
                unbilled = (unbilled or Decimal(0)) + amount
            continue
        tier = tier_of(item, as_of)
        if tier is Tier.NONE or not item.involves(person):
            continue
        amount = item.amount_for(basis, person)
        if amount is None:
            unknown[tier] += 1
            continue
        amounts[tier] += amount
        counts[tier] += 1
    horizon = as_of + dt.timedelta(days=DUES_WINDOW_DAYS)
    window = sorted(
        (d for d in dues if as_of <= d.due_date <= horizon), key=lambda d: (d.due_date, d.id)
    )
    known_total = sum((d.amount for d in window if d.amount is not None), Decimal(0))
    return LiquidityPosition(
        immediately_available=TierTotal(
            amounts[Tier.IMMEDIATE], counts[Tier.IMMEDIATE], unknown[Tier.IMMEDIATE]
        ),
        accessible_with_notice=TierTotal(
            amounts[Tier.NOTICE], counts[Tier.NOTICE], unknown[Tier.NOTICE]
        ),
        locked=TierTotal(amounts[Tier.LOCKED], counts[Tier.LOCKED], unknown[Tier.LOCKED]),
        dues=window,
        dues_total=known_total,
        dues_unknown=[d for d in window if d.amount is None],
        available_after_dues=amounts[Tier.IMMEDIATE] - known_total,
        unbilled_card_note=unbilled,
    )

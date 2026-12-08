"""Late fee (research R8). Only called when a rule exists; no rule means no fee."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from pfm.properties.domain.money import paise

BASES = ("fixed", "per_day", "percent_of_overdue")


@dataclass(frozen=True)
class LateFeeRule:
    covers: tuple[str, ...]  # rent | utilities | other
    grace_days: int
    basis: str
    value: Decimal
    applies_from: date
    cap: Decimal | None = None
    active: bool = True


@dataclass(frozen=True)
class OverdueItem:
    kind: str
    period: date
    due_date: date
    outstanding: Decimal


@dataclass(frozen=True)
class LateFee:
    amount: Decimal
    computation: str


def compute_late_fee(rule: LateFeeRule, item: OverdueItem, as_of: date) -> LateFee | None:
    """The fee for one overdue item, with a readable computation; None when nothing applies."""
    if not rule.active or item.kind not in rule.covers or item.outstanding <= 0:
        return None
    if item.period < rule.applies_from:
        return None
    days_late = (as_of - item.due_date).days
    if days_late <= rule.grace_days:
        return None
    if rule.basis == "fixed":
        raw = rule.value
        text = f"Fixed fee {rule.value}"
    elif rule.basis == "per_day":
        chargeable = days_late - rule.grace_days
        raw = rule.value * chargeable
        text = f"{rule.value} a day for {chargeable} days"
    else:
        raw = item.outstanding * rule.value / Decimal(100)
        text = f"{rule.value}% of {item.outstanding} overdue"
    amount = paise(raw)
    if rule.cap is not None and amount > rule.cap:
        amount = paise(rule.cap)
        text += f", capped at {amount}"
    if amount <= 0:
        return None
    return LateFee(amount, text)


def total_late_fee(rule: LateFeeRule | None, items: Sequence[OverdueItem], as_of: date) -> Decimal:
    if rule is None:
        return Decimal("0.00")
    fees = (compute_late_fee(rule, i, as_of) for i in items)
    return sum((f.amount for f in fees if f), Decimal("0.00"))

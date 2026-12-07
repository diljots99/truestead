"""Advance-tax schedule, shortfall and the optional interest estimate (a rule kind, OQ-6)."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from pfm.tax.domain.rules.model import AdvanceRules
from pfm.tax.domain.types import ZERO


@dataclass(frozen=True)
class InstalmentDue:
    sequence: int
    due_date: dt.date
    cumulative_percent: Decimal
    cumulative_due: Decimal
    paid: Decimal  # cumulative paid by the due date
    shortfall: Decimal
    past_due: bool
    interest_estimate: Decimal | None


@dataclass(frozen=True)
class Schedule:
    applies: bool
    reason: str | None
    instalments: tuple[InstalmentDue, ...]


def liability_for_advance(total_tax: Decimal, tds: Decimal) -> Decimal:
    """Advance tax is due on the tax left after TDS."""
    return max(ZERO, total_tax - tds)


def _months_late(due: dt.date, today: dt.date) -> int:
    months = (today.year - due.year) * 12 + today.month - due.month
    if today.day > due.day:
        months += 1
    return max(months, 0)


def schedule(
    rules: AdvanceRules,
    net_liability: Decimal,
    payments: list[tuple[dt.date, Decimal]],
    today: dt.date,
) -> Schedule:
    if net_liability < rules.threshold:
        return Schedule(
            False, "Your estimated tax after TDS is under the advance-tax threshold.", ()
        )
    rows: list[InstalmentDue] = []
    for seq, (due, pct) in enumerate(rules.instalments, start=1):
        cumulative_due = (net_liability * pct / Decimal(100)).quantize(Decimal("0.01"))
        paid = sum((a for d, a in payments if d <= due), ZERO)
        shortfall = max(ZERO, cumulative_due - paid)
        past = due < today
        interest = None
        if rules.interest_rate_per_month is not None and past and shortfall > 0:
            interest = shortfall * rules.interest_rate_per_month * _months_late(due, today)
        rows.append(InstalmentDue(seq, due, pct, cumulative_due, paid, shortfall, past, interest))
    return Schedule(True, None, tuple(rows))

"""Premium due generation (research R5): one due per instalment of a term."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from pfm.insurance.domain.types import RuleError
from pfm.insurance.domain.waiting_periods import add_months

STEP_MONTHS = {"monthly": 1, "quarterly": 3, "half_yearly": 6, "yearly": 12}


@dataclass(frozen=True)
class DueSpec:
    due_date: dt.date
    amount: Decimal
    grace_end_date: dt.date | None
    period_label: str


def period_label(due: dt.date) -> str:
    """The financial year the due falls in, for example 2026-27."""
    start = due.year if due.month >= 4 else due.year - 1
    return f"{start}-{(start + 1) % 100:02d}"


def grace_end(due: dt.date, grace_days: int | None) -> dt.date | None:
    return None if grace_days is None else due + dt.timedelta(days=grace_days)


def generate_dues(
    *,
    frequency: str,
    first_due: dt.date,
    amount: Decimal,
    term_end: dt.date | None,
    grace_days: int | None,
    premium_paying_years: int | None = None,
) -> list[DueSpec]:
    """Dues from the first due date until the term (or paying term) ends; a single premium has one.

    With no term end the owner has not said how long cover runs, so only the first year of
    instalments is generated; later ones appear when the term is saved or renewed.
    """
    if amount < 0:
        raise RuleError("A premium cannot be negative.")
    if frequency == "single":
        return [
            DueSpec(first_due, amount, grace_end(first_due, grace_days), period_label(first_due))
        ]
    step = STEP_MONTHS.get(frequency)
    if step is None:
        raise RuleError("Choose single, monthly, quarterly, half-yearly or yearly.")
    limit = term_end
    if premium_paying_years is not None:
        paying_end = add_months(first_due, premium_paying_years * 12) - dt.timedelta(days=1)
        limit = paying_end if limit is None else min(limit, paying_end)
    if limit is None:
        limit = add_months(first_due, 12) - dt.timedelta(days=1)
    dues: list[DueSpec] = []
    index = 0
    while True:
        day = add_months(first_due, index * step)
        if day > limit:
            break
        dues.append(DueSpec(day, amount, grace_end(day, grace_days), period_label(day)))
        index += 1
    return dues or [
        DueSpec(first_due, amount, grace_end(first_due, grace_days), period_label(first_due))
    ]

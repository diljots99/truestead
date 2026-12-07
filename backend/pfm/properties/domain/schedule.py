"""Rent schedule and escalation (research R3). Pure: no clock, no database.

Expected rent is a plan, not a ledger entry. Escalation compounds for `percent` and adds for
`amount`; every escalated figure is rounded to whole paise half-up (25,000 x 1.05 = 26,250.00).
"""

from __future__ import annotations

import calendar
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from pfm.properties.domain.money import paise

BASIS_CONTRACT = "contract"
BASIS_ESCALATED = "escalated"


class ScheduleError(ValueError):
    pass


@dataclass(frozen=True)
class Term:
    effective_from: date
    base_rent: Decimal
    due_day: int
    escalation_kind: str = "none"  # none | percent | amount
    escalation_value: Decimal | None = None
    escalation_interval_months: int | None = None
    escalation_anchor: date | None = None  # date of the first escalation, when not the anniversary


@dataclass(frozen=True)
class DueRow:
    period: date  # first day of the month the rent is for
    due_date: date
    amount: Decimal
    basis: str


def add_months(d: date, months: int) -> date:
    index = d.year * 12 + (d.month - 1) + months
    year, month = divmod(index, 12)
    month += 1
    return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def month_index(d: date) -> int:
    return d.year * 12 + d.month - 1


def validate_term(term: Term) -> None:
    if not 1 <= term.due_day <= 28:
        raise ScheduleError("The due day must be between 1 and 28")
    if term.base_rent < 0:
        raise ScheduleError("Rent cannot be negative")
    if term.escalation_kind not in ("none", "percent", "amount"):
        raise ScheduleError("Unknown escalation kind")
    if term.escalation_kind != "none" and (
        term.escalation_value is None
        or term.escalation_value < 0
        or not term.escalation_interval_months
        or term.escalation_interval_months < 1
    ):
        raise ScheduleError("Escalation needs a value and an interval in months")


def escalation_steps(term: Term, period: date) -> int:
    """How many escalations have taken effect by the month of `period`."""
    if term.escalation_kind == "none":
        return 0
    interval = term.escalation_interval_months or 0
    first = term.escalation_anchor or add_months(term.effective_from, interval)
    gap = month_index(period) - month_index(first)
    if gap < 0:
        return 0
    return 1 + gap // interval


def rent_for(term: Term, period: date) -> Decimal:
    """The contract rent for the month of `period` under `term`."""
    steps = escalation_steps(term, period)
    rent = paise(term.base_rent)
    if term.escalation_kind == "percent":
        factor = Decimal(1) + (term.escalation_value or Decimal(0)) / Decimal(100)
        for _ in range(steps):
            rent = paise(rent * factor)
    elif term.escalation_kind == "amount":
        rent = paise(rent + (term.escalation_value or Decimal(0)) * steps)
    return rent


def term_in_force(terms: Sequence[Term], on: date) -> Term | None:
    candidates = [t for t in terms if t.effective_from <= on]
    return max(candidates, key=lambda t: t.effective_from) if candidates else None


def build_schedule(
    start: date, end: date | None, terms: Sequence[Term], through: date
) -> list[DueRow]:
    """One row per month from the start month to the earlier of `end` and `through`."""
    if not terms:
        raise ScheduleError("A tenancy needs at least one term")
    for term in terms:
        validate_term(term)
    last = min(end, through) if end else through
    rows: list[DueRow] = []
    period = date(start.year, start.month, 1)
    while period <= last:
        due = period.replace(day=1)
        term = term_in_force(terms, period) or term_in_force(terms, start) or terms[0]
        due = period.replace(day=term.due_day)
        rows.append(
            DueRow(
                period=period,
                due_date=due,
                amount=rent_for(term, period),
                basis=BASIS_ESCALATED if escalation_steps(term, period) else BASIS_CONTRACT,
            )
        )
        period = add_months(period, 1)
    return rows

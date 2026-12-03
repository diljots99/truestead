"""The one place loan schedules are computed (research R8, SC-003).

Inputs are plain values; outputs are rows. Nothing here reads the database. Interest is rounded
to the paisa, half up, at each row; the final row clears the residual. Every figure is `Decimal`.
A second, independent implementation lives in the tests (`tests/support/amortisation_oracle.py`)
so the engine is never checked against itself.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal

from pfm.loans.domain.values import HUNDRED, add_months, emi_closed_form, paisa

MONTHLY_REDUCING = "monthly_reducing"
DAILY_ACTUAL_365 = "daily_actual_365"
MAX_ROWS = 1200  # 100 years: a guard against a runaway loop, never reached by a real loan


class ScheduleError(ValueError):
    """The inputs cannot produce a schedule (for example an EMI that never repays the loan)."""


@dataclass(frozen=True)
class TermSpec:
    """The terms in force from `effective_from`. `emi` and `tenure_months` may be None; at least
    one is needed. A tenure with no EMI means "tenure kept, EMI recomputed"."""

    effective_from: dt.date
    annual_rate: Decimal  # percent per year
    emi: Decimal | None = None
    tenure_months: int | None = None  # months remaining as stated at effective_from


@dataclass(frozen=True)
class PartPayment:
    on: dt.date
    amount: Decimal
    reduce: str = "tenure"  # "tenure" keeps the EMI, "emi" keeps the end date
    months_left: int | None = None  # for "emi": rows to keep; default from the stated tenure


@dataclass(frozen=True)
class Row:
    due_date: dt.date
    opening: Decimal
    interest: Decimal
    principal: Decimal
    closing: Decimal
    emi: Decimal


@dataclass(frozen=True)
class Schedule:
    rows: tuple[Row, ...]
    end_date: dt.date | None
    total_interest: Decimal
    extras: tuple[str, ...] = field(default=())


def period_interest(
    opening: Decimal, annual_rate: Decimal, method: str, start: dt.date, end: dt.date
) -> Decimal:
    if method == DAILY_ACTUAL_365:
        return paisa(opening * annual_rate / HUNDRED * (end - start).days / 365)
    return paisa(opening * annual_rate / (HUNDRED * 12))


def term_in_force(terms: list[TermSpec], day: dt.date) -> TermSpec | None:
    valid = [t for t in terms if t.effective_from <= day]
    return max(valid, key=lambda t: t.effective_from) if valid else None


def build(
    opening: Decimal,
    start: dt.date,
    terms: list[TermSpec],
    *,
    emi_day: int | None = None,
    method: str = MONTHLY_REDUCING,
    emi_up: bool = False,
    part_payments: list[PartPayment] | None = None,
    max_rows: int = MAX_ROWS,
) -> Schedule:
    """Rows from `start` (the date `opening` is outstanding) until the loan is repaid."""
    if opening < 0:
        raise ScheduleError("The outstanding amount can't be negative")
    first = term_in_force(terms, start)
    if first is None:
        raise ScheduleError("No terms are in force at the start date")
    if first.emi is None and first.tenure_months is None:
        raise ScheduleError("The EMI or the remaining tenure is needed")
    anchor = emi_day or start.day
    pending = sorted(part_payments or [], key=lambda p: p.on)
    rows: list[Row] = []
    balance = opening
    previous = start
    current: TermSpec | None = None
    emi = Decimal(0)
    stated_months = 0
    elapsed = 0  # rows since the current term began
    rows_left: int | None = None  # rows a tenure-driven EMI is meant to last
    index = 0
    while balance > 0:
        if len(rows) >= max_rows:
            raise ScheduleError("The EMI is too low to repay this loan")
        index += 1
        due = add_months(start, index, anchor)
        while pending and pending[0].on <= previous:
            balance, emi, rows_left = _apply_part(
                pending.pop(0), balance, emi, current, stated_months - elapsed, emi_up, rows_left
            )
        term = term_in_force(terms, due) or first
        if term is not current:
            current = term
            elapsed = 0
            stated_months = term.tenure_months or 0
            if term.emi is not None:
                emi = term.emi
                rows_left = None
            else:
                assert term.tenure_months is not None
                emi = emi_closed_form(balance, term.annual_rate, term.tenure_months, emi_up)
                rows_left = term.tenure_months
        interest = period_interest(balance, term.annual_rate, method, previous, due)
        if balance + interest <= emi or rows_left == 1:
            payment = balance + interest
            principal = balance
        else:
            if emi <= interest:
                raise ScheduleError("The EMI is too low to repay this loan")
            payment = emi
            principal = emi - interest
        closing = balance - principal
        rows.append(Row(due, balance, interest, principal, closing, payment))
        balance = closing
        previous = due
        elapsed += 1
        if rows_left is not None:
            rows_left -= 1
        while pending and pending[0].on <= due and balance > 0:
            balance, emi, rows_left = _apply_part(
                pending.pop(0), balance, emi, current, stated_months - elapsed, emi_up, rows_left
            )
            rows[-1] = Row(
                rows[-1].due_date,
                rows[-1].opening,
                rows[-1].interest,
                rows[-1].principal,
                balance,
                rows[-1].emi,
            )
    total = sum((r.interest for r in rows), start=Decimal(0))
    return Schedule(tuple(rows), rows[-1].due_date if rows else None, total)


def _apply_part(
    event: PartPayment,
    balance: Decimal,
    emi: Decimal,
    term: TermSpec | None,
    months_left: int,
    emi_up: bool,
    rows_left: int | None,
) -> tuple[Decimal, Decimal, int | None]:
    balance = max(balance - event.amount, Decimal(0))
    months_left = event.months_left if event.months_left is not None else months_left
    if event.reduce == "emi" and balance > 0 and term is not None and months_left > 0:
        emi = emi_closed_form(balance, term.annual_rate, months_left, emi_up)
        rows_left = months_left
    return balance, emi, rows_left


def outstanding_after(rows: tuple[Row, ...], day: dt.date, opening: Decimal) -> Decimal:
    """Projected outstanding on `day`: the closing of the last row due on or before it."""
    balance = opening
    for row in rows:
        if row.due_date <= day:
            balance = row.closing
        else:
            break
    return balance

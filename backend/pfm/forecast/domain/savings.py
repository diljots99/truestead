"""Disposable income, accrual savings, year-end savings and the six-month position (research R9).

Savings are on the accrual basis (plan Q8): income minus the expense part of every item minus the
everyday spending of all funding. Loan principal, SIPs, transfers and card-bill settlements
contribute nothing, because their `expense_amount` is zero.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from decimal import Decimal

from pfm.forecast.domain import calendar
from pfm.forecast.domain.model import (
    ZERO,
    DisposableLine,
    DisposableMonth,
    Position,
    Projected,
    SavingsMonth,
    YearEnd,
    q2,
)
from pfm.forecast.domain.ranges import scaled


def _months(as_of: dt.date, end: dt.date) -> list[str]:
    out = []
    cursor = (as_of + dt.timedelta(days=1)).replace(day=1)
    while cursor <= end:
        out.append(calendar.month_key(cursor))
        cursor = calendar.add_months(cursor, 1)
    return out


def disposable(
    items: Sequence[Projected], as_of: dt.date, end: dt.date
) -> tuple[DisposableMonth, ...]:
    """Both views for every coming month. Income minus committed outflows; SIPs listed apart."""
    rows: list[DisposableMonth] = []
    for month in _months(as_of, end):
        in_month = [i for i in items if calendar.month_key(i.item_date) == month]
        income = sum((i.income_amount for i in in_month), ZERO)
        investing = tuple(
            DisposableLine(i.label, i.source_ref, i.source_kind, i.amount)
            for i in in_month
            if i.direction == "out" and i.commitment_class == "investing"
        )
        committed_all = [
            i for i in items if i.direction == "out" and i.commitment_class == "committed"
        ]
        actual = [
            DisposableLine(i.label, i.source_ref, i.source_kind, i.amount)
            for i in committed_all
            if calendar.month_key(i.item_date) == month
        ]
        equivalent = [
            DisposableLine(i.label, i.source_ref, i.source_kind, i.amount)
            for i in committed_all
            if i.period_months == 1 and calendar.month_key(i.item_date) == month
        ]
        seen: set[str] = set()
        for i in committed_all:
            if i.period_months > 1 and i.source_ref not in seen:
                seen.add(i.source_ref)
                equivalent.append(
                    DisposableLine(
                        i.label, i.source_ref, i.source_kind, q2(i.amount / i.period_months)
                    )
                )
        for view, lines in (("actual_month", actual), ("monthly_equivalent", equivalent)):
            total = sum((line.amount for line in lines), ZERO)
            rows.append(
                DisposableMonth(month, view, income, total, income - total, tuple(lines), investing)
            )
    return tuple(rows)


def savings_months(
    items: Sequence[Projected],
    everyday: Sequence[tuple[str, str, Decimal, Decimal, Decimal]],
    as_of: dt.date,
    end: dt.date,
) -> tuple[SavingsMonth, ...]:
    """Accrual savings per month; the low and high bounds stack the items' own ranges."""
    rows = []
    for month in _months(as_of, end):
        income = expense = ZERO
        inc_low = inc_high = exp_low = exp_high = ZERO
        for i in items:
            if calendar.month_key(i.item_date) != month or i.item_date > end:
                continue
            if i.source_kind == "variable_spend":
                continue  # everyday spending is counted once, from the monthly estimate below
            income += i.income_amount
            expense += i.expense_amount
            inc_low += scaled(
                i.income_amount, i.amount, i.low_amount if i.direction == "in" else i.amount
            )
            inc_high += scaled(
                i.income_amount, i.amount, i.high_amount if i.direction == "in" else i.amount
            )
            exp_low += scaled(
                i.expense_amount, i.amount, i.low_amount if i.direction == "out" else i.amount
            )
            exp_high += scaled(
                i.expense_amount, i.amount, i.high_amount if i.direction == "out" else i.amount
            )
        day_typ = day_low = day_high = ZERO
        for key, _funding, typical, low, high in everyday:
            if key == month:
                day_typ += typical
                day_low += low
                day_high += high
        rows.append(
            SavingsMonth(
                month,
                income,
                expense,
                day_typ,
                income - expense - day_typ,
                inc_low - exp_high - day_high,
                inc_high - exp_low - day_low,
            )
        )
    return tuple(rows)


def year_end(months: Sequence[SavingsMonth], as_of: dt.date, actual: Decimal | None) -> YearEnd:
    """Actual savings to date (from F07) plus projected savings to 31 March; both stay visible."""
    end = calendar.fy_end(as_of)
    last = calendar.month_key(end)
    inside = [m for m in months if m.month <= last]
    projected = sum((m.savings for m in inside), ZERO)
    return YearEnd(
        fy_end=end,
        actual=actual,
        projected=projected,
        projected_low=sum((m.savings_low for m in inside), ZERO),
        projected_high=sum((m.savings_high for m in inside), ZERO),
        total=None if actual is None else actual + projected,
    )


def position(
    months: Sequence[SavingsMonth],
    horizon: dt.date,
    net_worth: Decimal | None,
    liquid_money: Decimal,
    loan_outstanding: Decimal | None,
) -> Position:
    """Projected net worth = current net worth + projected savings; investments held constant."""
    saved = sum((m.savings for m in months), ZERO)
    low = sum((m.savings_low for m in months), ZERO)
    high = sum((m.savings_high for m in months), ZERO)
    return Position(
        horizon=horizon,
        net_worth=None if net_worth is None else net_worth + saved,
        net_worth_low=None if net_worth is None else net_worth + low,
        net_worth_high=None if net_worth is None else net_worth + high,
        liquid_money=liquid_money,
        loan_outstanding=loan_outstanding,
    )

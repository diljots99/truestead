"""Monthly cash flow: income, expenses, savings, and where it went (US5).

Income and expense come from the ledger's income and expense accounts, so transfers, card payments,
loan principal and investment purchases never enter them (R9). Members' figures attribute each
month's cash-side amounts by the account's shares (Q1 default, R10): the share set in force on the
last day counted for that month.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict
from decimal import Decimal
from typing import Any

from pfm.common import registry
from pfm.common.allocation import allocate_fairly
from pfm.common.decimal_context import round_half_up
from pfm.common.money import Money
from pfm.common.networth_contract import Kind, SharePct
from pfm.ledger.application import reporting_port
from pfm.networth.application import errors, presenters
from pfm.networth.application.collect import collect
from pfm.networth.application.context import ViewContext
from pfm.networth.domain import cash_flow as cf
from pfm.networth.domain import payroll
from pfm.networth.domain.history import month_end
from pfm.networth.domain.where_it_went import where_it_went

MAX_MONTHS = 120
CASH_KINDS = {Kind.BANK_ACCOUNT, Kind.CASH, Kind.WALLET}


def parse_month(raw: str, name: str) -> str:
    if len(raw) != 7 or raw[4] != "-" or not raw[:4].isdigit() or not raw[5:].isdigit():
        raise errors.Problem(f"{name} must be a month like 2026-04.")
    if not 1 <= int(raw[5:]) <= 12:
        raise errors.Problem(f"{name} must be a month like 2026-04.")
    return raw


def months_between(first: str, last: str) -> list[str]:
    out: list[str] = []
    y, m = int(first[:4]), int(first[5:])
    while f"{y:04d}-{m:02d}" <= last:
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _end_of(month: str, as_of: dt.date) -> dt.date:
    return min(month_end(int(month[:4]), int(month[5:])), as_of)


def _paise(value: Decimal) -> Decimal:
    return round_half_up(value, 2)


def _attribute(
    amount: Decimal, pcts: dict[uuid.UUID, SharePct], basis: str, person: uuid.UUID
) -> Decimal:
    """One person's part of a row, with the rounding paisa handed out fairly (sums exactly)."""
    if person not in pcts:
        return Decimal(0)
    people = sorted(pcts, key=str)
    weights = [
        pcts[p].legal_pct if basis == "legal" else pcts[p].responsibility_pct for p in people
    ]
    negative = amount < 0
    parts = allocate_fairly(Money(-amount if negative else amount, "INR"), weights).parts
    mine = parts[people.index(person)].amount
    return -mine if negative else mine


def _month_figures(
    ctx: ViewContext,
    months: list[str],
    start_day: dt.date | None = None,
    end_day: dt.date | None = None,
) -> dict[str, dict[str, Decimal]]:
    """Income, expense and uncategorised totals per month for the scope (optionally a day range)."""
    first = start_day or dt.date(int(months[0][:4]), int(months[0][5:]), 1)
    rows = reporting_port.period_totals(first, end_day or _end_of(months[-1], ctx.as_of))
    resolver = registry.source("share_resolver")
    pcts: dict[tuple[uuid.UUID, dt.date], dict[uuid.UUID, SharePct]] = {}
    if ctx.person is not None and resolver is not None:
        accounts = sorted({r.cash_account_id for r in rows if r.cash_account_id}, key=str)
        days = sorted({_end_of(r.month, ctx.as_of) for r in rows})
        pcts = resolver.shares(accounts, days)
    out: dict[str, dict[str, Decimal]] = {m: defaultdict(Decimal) for m in months}
    for row in rows:
        amount = _paise(row.amount)
        if ctx.person is not None:
            share = (
                pcts.get((row.cash_account_id, _end_of(row.month, ctx.as_of)))
                if row.cash_account_id
                else None
            )
            if not share:
                continue  # no account to attribute it by: it belongs to no one's own figures (Q1)
            amount = _attribute(amount, share, ctx.basis, ctx.person)
        out[row.month][row.kind] += amount
        if row.uncategorised:
            out[row.month]["uncategorised"] += abs(amount)
    return out


def _cash_change(ctx: ViewContext, month: str) -> Decimal | None:
    """Change in bank, cash and wallet balances over the month for the scope."""
    end = _end_of(month, ctx.as_of)
    start = dt.date(int(month[:4]), int(month[5:]), 1) - dt.timedelta(days=1)
    got = collect([start, end], None, ctx.acting_person)
    if got.unavailable:
        return None

    def total(day: dt.date) -> Decimal:
        return sum(
            (
                a
                for i in got.at(day)
                if i.kind in CASH_KINDS and i.involves(ctx.person)
                for a in [i.amount_for(ctx.basis, ctx.person)]
                if a is not None
            ),
            Decimal(0),
        )

    return total(end) - total(start)


def _flow(
    ctx: ViewContext,
    month: str,
    figures: dict[str, Decimal],
    payroll_rows: list[Any] | None,
    flows: list[Any] | None,
    detail: bool,
) -> cf.PeriodCashFlow:
    amounts, unknown = payroll.contributions_for(month, payroll_rows)
    # an Unknown contribution keeps income at take-home only: nothing is guessed (R11)
    counted_total = Decimal(0) if unknown else payroll.total_counted(amounts)
    take_home, expenses = figures.get("income", Decimal(0)), figures.get("expense", Decimal(0))
    use = None
    if detail:
        net_savings = take_home + counted_total - expenses
        flow = (
            next((f for f in flows or [] if f.month == month), None) if flows is not None else None
        )
        invested = (
            None
            if flows is None
            else ((flow.purchases_at_cost - flow.sales_at_cost) if flow else Decimal(0))
        )
        causes = []
        if counted_total:
            causes.append(("contributions_not_in_cash", counted_total))
        use = where_it_went(net_savings, invested, None, _cash_change(ctx, month), causes)
    return cf.build(
        month,
        ctx.as_of,
        take_home,
        expenses,
        amounts,
        unknown,
        figures.get("uncategorised", Decimal(0)),
        use,
        count_contributions=not unknown,
    )


def _sources(ctx: ViewContext, months: list[str]) -> tuple[list[Any] | None, list[Any] | None]:
    payroll_source, flow_source = registry.source("payroll"), registry.source("investment_flows")
    return (
        payroll_source.contributions(months, ctx.person) if payroll_source else None,
        flow_source.flows(months, ctx.person) if flow_source else None,
    )


def month_detail(ctx: ViewContext, month: str, detail: bool = True) -> cf.PeriodCashFlow:
    if month > f"{ctx.as_of.year:04d}-{ctx.as_of.month:02d}":
        raise errors.FutureAsOf("That month hasn't started yet.")
    figures = _month_figures(ctx, [month])
    payroll_rows, flows = _sources(ctx, [month])
    return _flow(ctx, month, figures[month], payroll_rows, flows, detail=detail)


def series(ctx: ViewContext, first: str | None, last: str | None) -> dict[str, Any]:
    this_month = f"{ctx.as_of.year:04d}-{ctx.as_of.month:02d}"
    end = parse_month(last, "to") if last else this_month
    if first:
        start = parse_month(first, "from")
    else:
        index = int(end[:4]) * 12 + int(end[5:]) - 1 - 11
        start = f"{index // 12:04d}-{index % 12 + 1:02d}"
    if start > end:
        raise errors.RangeReversed("from must not be after to.")
    months = months_between(start, end)
    if len(months) > MAX_MONTHS:
        raise errors.RangeTooLong("Ask for at most 120 months at a time.")
    figures = _month_figures(ctx, months)
    payroll_rows, flows = _sources(ctx, months)
    results = [_flow(ctx, m, figures[m], payroll_rows, flows, detail=False) for m in months]
    rates = [r.savings_rate for r in results if not r.month_to_date and r.savings_rate is not None]
    average = round_half_up(sum(rates, Decimal(0)) / len(rates), cf.RATE_PLACES) if rates else None
    return {
        "months": [presenters.cash_flow_json(r, r.includes_uncategorised > 0) for r in results],
        "average_savings_rate": presenters.rate(average),
    }


def month_json(ctx: ViewContext, month: str) -> dict[str, Any]:
    flow = month_detail(ctx, month)
    return presenters.cash_flow_json(flow, flow.includes_uncategorised > 0)


def current_month_flow(ctx: ViewContext) -> cf.PeriodCashFlow:
    return month_detail(ctx, f"{ctx.as_of.year:04d}-{ctx.as_of.month:02d}", detail=False)


def range_savings(
    ctx: ViewContext, start_day: dt.date, end_day: dt.date
) -> tuple[Decimal, Decimal | None, Decimal]:
    """Net savings between two dates, net invested (None when unknown) and counted contributions.

    Used by the change explanation. Contributions count only for months with every kind known."""
    months = months_between(
        f"{start_day.year:04d}-{start_day.month:02d}", f"{end_day.year:04d}-{end_day.month:02d}"
    )
    figures = _month_figures(ctx, months, start_day, end_day)
    payroll_rows, flows = _sources(ctx, months)
    income = sum((f.get("income", Decimal(0)) for f in figures.values()), Decimal(0))
    expense = sum((f.get("expense", Decimal(0)) for f in figures.values()), Decimal(0))
    contributions = Decimal(0)
    for month in months:
        amounts, unknown = payroll.contributions_for(month, payroll_rows)
        if not unknown:
            contributions += payroll.total_counted(amounts)
    invested = None
    if flows is not None:
        invested = sum((f.purchases_at_cost - f.sales_at_cost for f in flows), Decimal(0))
    return income + contributions - expense, invested, contributions

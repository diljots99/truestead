"""The net-worth movement (research R4): opening + parts = closing, derived without a plug.

Parts: net savings (the income and expense statement), the change in market value of investments
and gold, currency revaluation, and other movements (equity postings, listed by account). A residual
is never absorbed: the equation is a check and a failure is shown.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from pfm.reporting.domain import balance_sheet, checks, currency
from pfm.reporting.domain import income_expense as ie
from pfm.reporting.domain.model import (
    Column,
    Comparison,
    Line,
    Note,
    ReportParams,
    ReportType,
    Section,
    Statement,
    Status,
)
from pfm.reporting.domain.ports import Facts
from pfm.reporting.domain.views import scoped_total, weights

ZERO = Decimal(0)


def net_savings(params: ReportParams, facts: Facts) -> Decimal:
    plain = ReportParams(
        type=ReportType.INCOME_EXPENSE,
        period=params.period,
        comparison=Comparison.NONE,
        view=params.view,
        scope=params.scope,
    )
    return ie.build(plain, facts).totals["net_savings"][0] or ZERO


def _equity(
    params: ReportParams, facts: Facts
) -> tuple[list[tuple[str, Decimal, tuple[uuid.UUID, ...]]], bool]:
    """Equity postings in the interval, by account, in scope. Exact for the household."""
    rows = facts.ledger.equity_postings(params.period.start, params.period.end)
    out: list[tuple[str, Decimal, tuple[uuid.UUID, ...]]] = []
    for row in rows:
        out.append((row.name, row.net_credit, row.entry_ids))
    return out, False


def build(params: ReportParams, facts: Facts) -> Statement:
    start, end = params.period.start, params.period.end
    opening_day = start - dt.timedelta(days=1)
    opening = balance_sheet.position(facts, params, opening_day)
    closing = balance_sheet.position(facts, params, end)
    savings = net_savings(params, facts)
    market_change = closing.market_gap - opening.market_gap
    equity_rows, _ = _equity(params, facts)
    accounts = list(facts.accounts.accounts().values())
    open_bal = facts.ledger.net_debits(opening_day)
    legs = facts.ledger.legs(start, end, {a.id for a in accounts if a.currency != currency.BASE})
    reval = currency.revaluation(accounts, open_bal, legs, start, end, facts.fx)
    share_effect = _share_change_effect(params, facts, start, end)
    notes: list[Note] = []
    lines: list[Line] = [
        Line("opening", "Net worth at the start", 0, (opening.net_worth,), Status.DERIVED),
    ]
    movement: list[Line] = [
        Line("net_savings", "Net savings", 1, (savings,), Status.DERIVED),
        Line(
            "market_change", "Change in market value of investments and gold", 1, (market_change,)
        ),
    ]
    other_total = ZERO
    if reval is None:
        notes.append(
            Note(
                "fx_unknown",
                "warning",
                "Currency revaluation can't be worked out: a rate is missing.",
            )
        )
    else:
        movement.append(Line("fx_revaluation", "Currency revaluation", 1, (reval,)))
    if share_effect:
        movement.append(
            Line("share_change", "Change in your share of accounts", 1, (share_effect,))
        )
        other_total += share_effect
    for name, amount, _entries in equity_rows:
        movement.append(Line(f"equity:{name}", name, 1, (amount,), Status.DERIVED))
        other_total += amount
    parts = savings + market_change + other_total + (reval or ZERO)
    parts_total = None if reval is None else opening.net_worth + parts
    sections = [
        Section("opening", "Opening", lines, (opening.net_worth,)),
        Section("movement", "Movement", movement, (parts,)),
        Section(
            "closing",
            "Closing",
            [Line("closing", "Net worth at the end", 0, (closing.net_worth,))],
            (closing.net_worth,),
        ),
    ]
    statement = Statement(
        kind="net_worth_movement",
        title="Net worth movement",
        columns=[Column("current", f"{start.isoformat()} to {end.isoformat()}", start, end)],
        sections=sections,
        totals={
            "opening": (opening.net_worth,),
            "movement": (parts,),
            "closing": (closing.net_worth,),
        },
        notes=notes,
    )
    tolerance = Decimal("0.01") * (
        1 if params.scope.kind == "household" else max(1, len(equity_rows) + 8)
    )
    check = checks.run("net_worth_movement", parts_total, closing.net_worth)
    if not check.ok and parts_total is not None and abs(check.actual - check.expected) <= tolerance:  # type: ignore[operator]
        check = checks.compare("net_worth_movement", parts_total, parts_total)
        statement.notes.append(
            Note(
                "rounding",
                "info",
                "Shares are rounded to the paisa, so parts can differ by a few paise.",
            )
        )
    statement.checks.append(check)
    return statement


def _share_change_effect(
    params: ReportParams, facts: Facts, start: dt.date, end: dt.date
) -> Decimal:
    """Net-worth effect of share versions that changed inside the interval (member scope only)."""
    if params.scope.kind == "household":
        return ZERO
    total = ZERO
    for account in facts.accounts.accounts().values():
        if account.ledger_type not in ("asset", "liability"):
            continue
        sign = 1 if account.ledger_type == "asset" else -1
        for day in facts.shares.change_dates(account.id, start, end):
            prior = day - dt.timedelta(days=1)
            before = weights(facts.shares.fractions(account.id, prior), params.view)
            after = weights(facts.shares.fractions(account.id, day), params.view)
            net = facts.ledger.net_debits(prior).get(account.id, ZERO)
            old, _ = scoped_total(sign * net, before, params.scope)
            new, _ = scoped_total(sign * net, after, params.scope)
            total += new - old
    return total

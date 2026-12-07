"""Spending, EMIs and savings from the net-worth, loans and cards application layers.

No category is marked essential anywhere yet, so the essential average is the average of all
expense categories and says so (research R8, the F12 fallback). Disposable income has no public
provider yet and stays Unknown.
"""

from __future__ import annotations

import calendar
import datetime as dt
from decimal import Decimal
from typing import Any

from pfm.accounts.application import card_port
from pfm.cards.application import public as cards_public
from pfm.goals.application import ports as p
from pfm.goals.domain.types import last_completed_months, round_paisa
from pfm.identity.application.membership import owner_actor
from pfm.loans.application import core, loan_list
from pfm.networth.application import cash_flow
from pfm.networth.application.context import build_context, read_transaction

ZERO = Decimal(0)


def _months(as_of: dt.date, count: int) -> list[str]:
    return last_completed_months(as_of, count)


class SpendingAverage:
    def monthly_average(self, months: int, as_of: dt.date) -> p.Essential | p.Unavailable:
        actor = owner_actor()
        if actor is None:
            return p.Unavailable("no_owner")
        ctx = build_context(actor, "household", "responsibility", as_of)
        with read_transaction():
            flows = [cash_flow.month_detail(ctx, m, detail=False) for m in _months(as_of, months)]
        if not flows:
            return p.Unavailable("no_history")
        total = sum((f.expenses for f in flows), ZERO)
        return p.Essential(round_paisa(total / len(flows)), all_categories_fallback=True)


class NetWorthSavings:
    def monthly_averages(self, as_of: dt.date) -> p.Savings | p.Unavailable:
        actor = owner_actor()
        if actor is None:
            return p.Unavailable("no_owner")
        ctx = build_context(actor, "household", "responsibility", as_of)
        with read_transaction():
            flows = [cash_flow.month_detail(ctx, m, detail=False) for m in _months(as_of, 6)]
        average = round_paisa(sum((f.net_savings for f in flows), ZERO) / len(flows))
        return p.Savings(average, None)


def _bounds(month: dt.date) -> tuple[dt.date, dt.date]:
    return month.replace(day=1), month.replace(day=calendar.monthrange(month.year, month.month)[1])


def _emi_now(loan: Any, as_of: dt.date) -> Decimal | None:
    first, last = _bounds(as_of)
    if (loan.start_date and loan.start_date > last) or (
        loan.maturity_date and loan.maturity_date < first
    ):
        return ZERO
    term = core.term_on(loan, as_of)
    if term is None or term.emi_amount is None:
        return None
    return Decimal(term.emi_amount)


class LoanAndCardEmis:
    """The current monthly EMI total, loans and card EMI plans. A loan or plan with no recorded
    instalment makes the whole total Unknown rather than a partial figure."""

    def current_monthly_total(self, as_of: dt.date) -> Decimal | p.Unavailable:
        actor = owner_actor()
        if actor is None:
            return p.Unavailable("no_owner")
        total = ZERO
        for row in loan_list.rows(actor, "responsibility", as_of):
            loan = row.loan
            if loan.lifecycle != "active" or loan.repayment_pattern != "emi":
                continue
            amount = _emi_now(loan, as_of)
            if amount is None:
                return p.Unavailable("instalment_not_recorded")
            total += amount
        visible = {c.id for c in card_port.list_cards(actor)}
        for plan in cards_public.list_emi_plans("active"):
            if plan.account_id not in visible:
                continue
            if plan.instalment_amount is None:
                return p.Unavailable("instalment_not_recorded")
            total += plan.instalment_amount
        return total

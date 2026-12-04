"""Monthly EMIs from loans (007) and card EMI plans (006), through their application layers.

Each loan's instalment is the one in force in that month's terms; card plans count in every month
while active. Card revolving balances are not EMIs and are never included."""

from __future__ import annotations

import calendar
import datetime as dt
from decimal import Decimal
from typing import Any

from pfm.accounts.application import card_port
from pfm.cards.application import public as cards_public
from pfm.health.application import ports as p
from pfm.health.domain.types import Unknown
from pfm.identity.application.membership import Actor
from pfm.loans.application import core, loan_list

ZERO = Decimal(0)


def _actor(q: p.Query) -> Actor:
    if q.person is None:
        return Actor(q.user_id, "owner", q.actor_person)
    return Actor(q.user_id, "member", q.person)


def _bounds(month: str) -> tuple[dt.date, dt.date]:
    y, m = int(month[:4]), int(month[5:])
    return dt.date(y, m, 1), dt.date(y, m, calendar.monthrange(y, m)[1])


def _emi_in(loan: Any, month: str, day: dt.date | None) -> Decimal | None:
    """The instalment in force in the month: zero when the loan is not running then, None when
    it runs but no instalment is recorded."""
    first, last = _bounds(month)
    if (loan.start_date and loan.start_date > last) or (
        loan.maturity_date and loan.maturity_date < first
    ):
        return ZERO
    term = core.term_on(loan, day or last)
    if term is None or term.emi_amount is None:
        return None
    return Decimal(term.emi_amount)


class LoanAndCardEmis:
    def emis(self, q: p.Query, months: list[str]) -> p.Emis | Unknown:
        actor = _actor(q)
        by_month = {m: ZERO for m in months}
        current = ZERO
        unknown = 0
        other = False
        today_month = f"{q.as_of.year:04d}-{q.as_of.month:02d}"
        for row in loan_list.rows(actor, q.basis, q.as_of):
            loan = row.loan
            if loan.lifecycle != "active" or loan.repayment_pattern != "emi":
                continue
            share = Decimal(1) if q.person is None else (row.my_pct or ZERO) / 100
            other = other or row.held_by_others
            known = True
            for month in months:
                amount = _emi_in(loan, month, None)
                if amount is None:
                    known = False
                elif amount:
                    by_month[month] += amount * share
            here = _emi_in(loan, today_month, q.as_of)
            if here is None:
                known = False
            else:
                current += here * share
            unknown += 0 if known else 1
        visible = {c.id for c in card_port.list_cards(actor)}
        for plan in cards_public.list_emi_plans("active"):
            if plan.account_id not in visible:
                continue
            if plan.instalment_amount is None:
                unknown += 1
                continue
            for month in months:
                by_month[month] += plan.instalment_amount
            current += plan.instalment_amount
        return p.Emis(by_month, current, unknown, other)

"""The loans list and totals (US1, US5; research R23, R24). Unknown loans are left out of the
sums and counted, never added as zero."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from pfm.accounts.application import loan_port
from pfm.identity.application.membership import Actor
from pfm.loans.application import core, ports, read_models, schedule
from pfm.loans.infrastructure.models import Loan


@dataclass(frozen=True)
class LoanRow:
    loan: Loan
    account: loan_port.LoanAccount
    outstanding: Decimal | None
    status: str
    my_pct: Decimal | None
    held_by_others: bool
    next_due: dt.date | None


def visible_loans(actor: Actor) -> list[tuple[Loan, loan_port.LoanAccount]]:
    ids = loan_port.visible_ids(actor)
    out = []
    for loan in Loan.objects.order_by("created_at"):
        if loan.financial_account_id in ids:
            account = loan_port.system_loan_account(loan.financial_account_id)
            assert account is not None
            out.append((loan, account))
    return out


def my_pct(
    actor: Actor, account: loan_port.LoanAccount, day: dt.date, basis: str
) -> tuple[Decimal | None, bool]:
    holders = loan_port.holders(account.id, day)
    mine = next((h for h in holders if h.person_id == actor.person_id), None)
    pct = None
    if mine is not None:
        pct = mine.responsibility_pct if basis == "responsibility" else mine.legal_pct
    return pct, mine is None or (pct is not None and pct < Decimal(100))


def rows(
    actor: Actor, basis: str = "responsibility", as_of: dt.date | None = None
) -> list[LoanRow]:
    day = as_of or core.today()
    out = []
    for loan, account in visible_loans(actor):
        figures = read_models.figures(loan, account, day)
        pct, others = my_pct(actor, account, day, basis)
        out.append(
            LoanRow(
                loan, account, figures.outstanding, figures.status, pct, others, figures.next_due
            )
        )
    return out


@dataclass(frozen=True)
class Totals:
    as_of: dt.date
    projection: bool
    basis: str
    total_outstanding: Decimal
    my_share: Decimal
    unknown_count: int
    card_emi_remaining: Decimal
    card_emi_count: int
    lent_out: Decimal
    currency: str = "INR"


def totals(actor: Actor, as_of: dt.date | None = None, basis: str = "responsibility") -> Totals:
    today = core.today()
    day = as_of or today
    future = day > today
    total = mine = lent = Decimal(0)
    unknown = 0
    for loan, account in visible_loans(actor):
        if loan.lifecycle != Loan.Lifecycle.ACTIVE:
            continue
        value = (
            schedule.outstanding_projected(loan, account, day)
            if future
            else read_models.outstanding_on(loan, account, day)
        )
        if value is None:
            unknown += 1
            continue
        if loan.kind == Loan.Kind.PRIVATE_GIVEN:
            lent += value
            continue
        total += value
        pct, _ = my_pct(actor, account, day, basis)
        mine += value * (pct or Decimal(0)) / 100
    card_total = Decimal(0)
    card_count = 0
    for plan in ports.cards().list(day):
        remaining = plan.remaining_principal
        if future and plan.remaining_instalments:
            months = max((day.year - today.year) * 12 + day.month - today.month, 0)
            remaining = (
                remaining * max(plan.remaining_instalments - months, 0) / plan.remaining_instalments
            )
        card_total += remaining
        card_count += 1
    return Totals(day, future, basis, total, mine, unknown, card_total, card_count, lent)

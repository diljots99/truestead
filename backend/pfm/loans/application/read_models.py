"""Derived figures for one loan, computed on read (research R3). Nothing here is stored."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from pfm.accounts.application.loan_port import LoanAccount
from pfm.common import memo
from pfm.ledger.application import loan_port as ledger_port
from pfm.loans.application import core
from pfm.loans.domain import amortisation as engine
from pfm.loans.domain.amortisation import period_interest
from pfm.loans.domain.status import outstanding_status
from pfm.loans.infrastructure.models import Disbursal, Loan, LoanSoa, Repayment


@dataclass(frozen=True)
class Figures:
    outstanding: Decimal | None
    status: str
    as_of: dt.date
    accrued_interest: Decimal | None
    sanctioned_undisbursed: Decimal | None
    next_due: dt.date | None
    available_limit: Decimal | None
    currency: str


def current_repayments(loan: Loan) -> list[Repayment]:
    """The latest row of each payment: those no other row supersedes."""
    return list(
        memo.cached(
            ("loan-repayments", loan.id),
            lambda: list(
                Repayment.objects.filter(loan=loan, superseded_by__isnull=True).order_by(
                    "paid_on", "created_at"
                )
            ),
        )
    )


def verified_through(loan: Loan) -> dt.date | None:

    def read() -> dt.date | None:
        soa = (
            LoanSoa.objects.filter(loan=loan, state=LoanSoa.State.RECONCILED)
            .order_by("-period_end")
            .first()
        )
        return soa.period_end if soa else None

    return memo.cached(("loan-verified-through", loan.id), read)


def status_on(loan: Loan, account: LoanAccount, as_of: dt.date) -> str:
    through = verified_through(loan)
    moved = through is not None and ledger_port.moved_after(account.ledger_account_id, through)
    has_basis = account.opening_balance_known or Disbursal.objects.filter(loan=loan).exists()
    return outstanding_status(
        has_basis=has_basis, verified_through=through, as_of=as_of, moved_since_verification=moved
    )


def outstanding_on(loan: Loan, account: LoanAccount, as_of: dt.date) -> Decimal | None:
    """The ledger balance, or None (Unknown) when there is no opening balance or disbursal."""
    has_basis = account.opening_balance_known or Disbursal.objects.filter(loan=loan).exists()
    return core.balance(account, as_of) if has_basis else None


def accrued_interest(
    loan: Loan, account: LoanAccount, outstanding: Decimal | None, as_of: dt.date
) -> Decimal | None:
    """Interest since the last payment at the rate in force. Derived, never posted (R6)."""
    if outstanding is None or outstanding <= 0:
        return None
    term = core.term_on(loan, as_of)
    if term is None or term.effective_rate is None:
        return None
    paid = [r.paid_on for r in current_repayments(loan) if r.paid_on <= as_of]
    since = max(paid) if paid else (loan.start_date or account.open_date)
    return period_interest(
        outstanding, Decimal(term.effective_rate), engine.DAILY_ACTUAL_365, min(since, as_of), as_of
    )


def figures(loan: Loan, account: LoanAccount, as_of: dt.date | None = None) -> Figures:
    day = as_of or core.today()
    outstanding = outstanding_on(loan, account, day)
    disbursed = sum(
        (Decimal(d.amount) for d in Disbursal.objects.filter(loan=loan, disbursal_date__lte=day)),
        start=Decimal(0),
    )
    undisbursed = (
        max(Decimal(loan.sanctioned_amount) - disbursed, Decimal(0))
        if loan.sanctioned_amount is not None
        else None
    )
    next_due = None
    if loan.recurring_item_id is not None:
        upcoming = [
            e.occurrence_date
            for e in ledger_port.expected_for_item(loan.recurring_item_id)
            if e.state == "upcoming" and e.occurrence_date >= day
        ]
        next_due = min(upcoming) if upcoming else None
    available = None
    if loan.credit_limit is not None and outstanding is not None:
        available = max(Decimal(loan.credit_limit) - outstanding, Decimal(0))
    return Figures(
        outstanding,
        status_on(loan, account, day),
        day,
        accrued_interest(loan, account, outstanding, day),
        undisbursed,
        next_due,
        available,
        account.currency,
    )

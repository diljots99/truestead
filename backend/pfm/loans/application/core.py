"""Shared helpers for the loan services: who may touch a loan, today's date, terms in force."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from pfm.accounts.application import loan_port
from pfm.audit.application.services import AuditActor
from pfm.common import memo
from pfm.common.clock import household_today
from pfm.common.money import Money
from pfm.common.problems import NotVisible
from pfm.identity.application.membership import Actor, current_tenant
from pfm.ledger.application import loan_port as ledger_port
from pfm.ledger.application.posting import PostingContext
from pfm.loans.application.errors import NotYourLoan
from pfm.loans.domain.amortisation import TermSpec
from pfm.loans.infrastructure.models import Loan, LoanTermVersion


def today() -> dt.date:
    return household_today(current_tenant().time_zone)


def require_owner(actor: Actor) -> None:
    if not actor.is_owner:
        raise NotYourLoan("Ask the household owner to change loans.")


def get_loan(actor: Actor, loan_id: uuid.UUID) -> tuple[Loan, loan_port.LoanAccount]:
    """A loan this person may see, with its backing account."""
    loan: Loan | None = Loan.objects.filter(id=loan_id).first()
    if loan is None:
        raise NotVisible("No such loan.")
    try:
        account = loan_port.get_loan_account(actor, loan.financial_account_id)
    except NotVisible as exc:
        raise NotVisible("No such loan.") from exc
    return loan, account


def derived_ctx(audit: AuditActor, reason: str) -> PostingContext:
    from pfm.ledger.application import accounts_port

    return accounts_port.derived_context(audit, reason)


def inferred_ctx(audit: AuditActor) -> PostingContext:
    return PostingContext(actor=audit)


def money(amount: Decimal | str | int, account: loan_port.LoanAccount) -> Money:
    return Money(amount, account.currency)


def effective_rate(
    rate_kind: str, fixed: Decimal | None, benchmark: Decimal | None, spread: Decimal | None
) -> Decimal | None:
    """Fixed rate, or benchmark plus spread; None (Unknown) when a part is missing."""
    if rate_kind == "fixed":
        return fixed
    if benchmark is None or spread is None:
        return None
    return benchmark + spread


def current_terms(loan: Loan) -> list[LoanTermVersion]:
    """The versions in force: those no later row supersedes, oldest first."""
    return list(
        memo.cached(
            ("loan-terms", loan.id),
            lambda: list(
                LoanTermVersion.objects.filter(loan=loan, superseded_by__isnull=True).order_by(
                    "effective_from", "created_at"
                )
            ),
        )
    )


def term_on(loan: Loan, day: dt.date) -> LoanTermVersion | None:
    valid = [t for t in current_terms(loan) if t.effective_from <= day]
    return valid[-1] if valid else None


def term_specs(loan: Loan) -> list[TermSpec] | None:
    """Engine inputs from the term history; None when any version has no rate (Unknown)."""
    specs = []
    for t in current_terms(loan):
        if t.effective_rate is None:
            return None
        specs.append(
            TermSpec(
                t.effective_from,
                Decimal(t.effective_rate),
                Decimal(t.emi_amount) if t.emi_amount is not None else None,
                t.tenure_months_remaining,
            )
        )
    return specs or None


def balance(account: loan_port.LoanAccount, as_of: dt.date | None = None) -> Decimal:
    return ledger_port.balance(account.ledger_account_id, as_of).amount

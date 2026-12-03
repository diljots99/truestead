"""Private loans given and taken: optional terms, commitments, guidance (US7, research R19).
Null means not agreed or unknown, never zero."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction

from pfm.accounts.application import loan_port
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import loan_port as ledger_port
from pfm.loans.application import core, emi_schedule, read_models
from pfm.loans.application import settings as loan_settings
from pfm.loans.application.errors import LoanNotAllowed
from pfm.loans.domain import guidance
from pfm.loans.infrastructure.models import Disbursal, Loan, PrivateLoanTerms

FIELDS = (
    "interest_rate",
    "interest_kind",
    "interest_due",
    "commitment_kind",
    "commitment_text",
    "target_date",
    "instalment_amount",
    "instalment_frequency",
    "reminder_lead_days",
)


def _private(loan: Loan) -> None:
    if loan.kind not in (Loan.Kind.PRIVATE_TAKEN, Loan.Kind.PRIVATE_GIVEN):
        raise LoanNotAllowed("Only private loans have these terms.")


@transaction.atomic
def set_terms(
    actor: Actor, audit: AuditActor, loan: Loan, changes: dict[str, object]
) -> PrivateLoanTerms:
    core.require_owner(actor)
    _private(loan)
    if changes.get("interest_kind") not in (None, "simple", "compound"):
        raise Problem("Interest is simple or compound.")
    if changes.get("interest_due") not in (
        None,
        "monthly",
        "quarterly",
        "yearly",
        "at_end",
        "none",
    ):
        raise Problem("Choose when interest is due.")
    if changes.get("commitment_kind") not in (
        None,
        "fixed_schedule",
        "target_date",
        "interest_only",
        "best_effort",
    ):
        raise Problem("That isn't a kind of commitment.")
    terms, _ = PrivateLoanTerms.objects.get_or_create(
        loan=loan, defaults={"created_by": audit.actor_id}
    )
    for key in FIELDS:
        if key in changes:
            setattr(terms, key, changes[key])
    terms.save()
    record_audit(
        audit,
        "change_terms",
        "loan_private_terms",
        terms.id,
        after={k: str(changes[k]) for k in changes if k in FIELDS and k != "commitment_text"},
    )
    emi_schedule.sync(actor, audit, loan)
    return terms  # type: ignore[no-any-return]


@transaction.atomic
def advance(
    actor: Actor,
    audit: AuditActor,
    loan: Loan,
    account: loan_port.LoanAccount,
    *,
    on: dt.date,
    amount: Decimal,
    from_financial_account_id: uuid.UUID,
) -> Disbursal:
    """Money lent to someone (an asset) or received from a lender (a liability)."""
    core.require_owner(actor)
    _private(loan)
    if amount <= 0:
        raise Problem("The amount must be above zero.")
    bank = loan_port.ledger_account_of(from_financial_account_id)
    if bank is None:
        raise Problem("Choose one of your accounts.")
    ctx = core.derived_ctx(audit, "private_loan_advance")
    money = core.money(amount, account)
    if loan.kind == Loan.Kind.PRIVATE_GIVEN:
        entry = ledger_port.post_receivable_advance(on, money, account.ledger_account_id, bank, ctx)
    else:
        entry = ledger_port.post_disbursal_to_account(
            on, money, account.ledger_account_id, bank, ctx
        )
    row = Disbursal.objects.create(
        loan=loan,
        disbursal_date=on,
        amount=amount,
        recipient_kind="own_account",
        recipient_financial_account_id=from_financial_account_id,
        entry_id=entry,
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "create",
        "loan_disbursal",
        row.id,
        after={"loan_id": str(loan.id), "amount": str(amount)},
    )
    return row  # type: ignore[no-any-return]


def interest_due(
    loan: Loan, account: loan_port.LoanAccount, on: dt.date | None = None
) -> Decimal | None:
    day = on or core.today()
    terms = PrivateLoanTerms.objects.filter(loan=loan).first()
    outstanding = read_models.outstanding_on(loan, account, day)
    if terms is None or outstanding is None:
        return None
    repayments = read_models.current_repayments(loan)
    since = repayments[-1].paid_on if repayments else (loan.start_date or account.open_date)
    return guidance.accrued_interest(
        outstanding,
        Decimal(terms.interest_rate) if terms.interest_rate is not None else None,
        terms.interest_kind,
        since,
        day,
    )


@dataclass(frozen=True)
class Guidance:
    suggested_instalment: Decimal | None
    progress: str
    lead_days: int


def commitment_guidance(
    loan: Loan, account: loan_port.LoanAccount, on: dt.date | None = None
) -> Guidance:
    day = on or core.today()
    terms = PrivateLoanTerms.objects.filter(loan=loan).first()
    outstanding = read_models.outstanding_on(loan, account, day)
    lead = (
        terms.reminder_lead_days
        if terms is not None and terms.reminder_lead_days is not None
        else loan_settings.get().reminder_lead_days_target
    )
    if terms is None or terms.target_date is None or outstanding is None:
        return Guidance(None, guidance.NO_TARGET, lead)
    original = (
        sum((Decimal(d.amount) for d in Disbursal.objects.filter(loan=loan)), start=Decimal(0))
        or outstanding
    )
    start = loan.start_date or account.open_date
    return Guidance(
        guidance.instalment_suggestion(outstanding, day, terms.target_date),
        guidance.progress_state(original - outstanding, original, start, terms.target_date, day),
        lead,
    )

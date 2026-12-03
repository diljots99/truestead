"""Record an actual part-payment or foreclosure and its effect on the terms (US6, research R15)."""

from __future__ import annotations

from decimal import Decimal

from django.db import transaction

from pfm.accounts.application.loan_port import LoanAccount
from pfm.audit.application.services import AuditActor
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor
from pfm.loans.application import core, lifecycle, read_models, repayments, terms
from pfm.loans.application.register import TermInput
from pfm.loans.infrastructure.models import Loan, LoanTermVersion, Repayment


@transaction.atomic
def record(
    actor: Actor,
    audit: AuditActor,
    loan: Loan,
    account: LoanAccount,
    data: repayments.PaymentInput,
    *,
    effect: str,
    new_emi: Decimal | None = None,
    new_tenure_months: int | None = None,
) -> Repayment:
    """A part-payment or foreclosure as an ordinary repayment, plus a new term version when the
    owner says what the lender did (EMI reduced, tenure reduced), and closure at a zero balance."""
    if data.kind not in ("part_payment", "foreclosure"):
        raise Problem("This records a part-payment or a foreclosure.")
    if effect not in ("emi_reduced", "tenure_reduced", "closed", "unknown"):
        raise Problem("Say what the lender did: reduced the EMI, reduced the tenure, or closed it.")
    row = repayments.record_repayment(actor, audit, loan, account, _with_effect(data, effect))
    term = core.term_on(loan, data.paid_on)
    if effect in ("emi_reduced", "tenure_reduced") and term is not None:
        if effect == "emi_reduced" and new_emi is None:
            raise Problem("Enter the new EMI the lender set.")
        if effect == "tenure_reduced" and new_tenure_months is None:
            raise Problem("Enter the new remaining tenure the lender set.")
        terms.record_change(
            actor,
            audit,
            loan,
            TermInput(
                effective_from=data.paid_on,
                rate_kind=term.rate_kind,
                fixed_rate=term.fixed_rate,
                benchmark_name=term.benchmark_name,
                benchmark_value=term.benchmark_value,
                spread=term.spread,
                emi_amount=new_emi if effect == "emi_reduced" else term.emi_amount,
                tenure_months=new_tenure_months if effect == "tenure_reduced" else None,
                change_kind=LoanTermVersion.Change.PART_PAYMENT,
            ),
            correct=any(t.effective_from == data.paid_on for t in core.current_terms(loan)),
        )
    cleared = read_models.outstanding_on(loan, account, data.paid_on) == Decimal(0)
    if cleared and (effect == "closed" or data.kind == "foreclosure"):
        lifecycle.close(actor, audit, loan, data.paid_on)
    return row


def _with_effect(data: repayments.PaymentInput, effect: str) -> repayments.PaymentInput:
    from dataclasses import replace

    return replace(data, effect=effect)

"""Moratorium and capitalised interest: posted only when a statement row shows it (US4, R7)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from django.db import transaction

from pfm.accounts.application.loan_port import LoanAccount
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import loan_port as ledger_port
from pfm.loans.application import core
from pfm.loans.infrastructure.models import Loan, LoanSoaRow, Repayment


@transaction.atomic
def capitalise(
    actor: Actor, audit: AuditActor, loan: Loan, account: LoanAccount, row: LoanSoaRow
) -> Repayment:
    """Add the interest a statement row shows to the loan: D interest expense / C loan."""
    core.require_owner(actor)
    amount = Decimal(row.interest) or Decimal(row.total)
    if row.row_kind != "capitalisation" or row.soa.loan_id != loan.id or amount <= 0:
        raise Problem("Only a capitalisation row of this loan, above zero, can be added.")
    if Repayment.objects.filter(loan=loan, soa_row_id=row.id).exists():
        raise Problem("This row was already added to the loan.")
    entry = ledger_port.post_capitalised_interest(
        row.row_date,
        core.money(amount, account),
        account.ledger_account_id,
        core.derived_ctx(audit, "loan_capitalised_interest"),
    )
    result: Repayment = Repayment.objects.create(
        loan=loan,
        entry_id=entry,
        paid_on=row.row_date,
        kind="capitalisation",
        principal_amount=0,
        interest_amount=amount,
        charges_amount=0,
        split_status="verified",
        soa_row_id=row.id,
        created_by=audit.actor_id,
    )
    record_audit(audit, "record", "loan_repayment", result.id, after={"capitalised": str(amount)})
    return result


def in_moratorium(loan: Loan, day: dt.date) -> bool:
    term = core.term_on(loan, day)
    return bool(term and term.moratorium_until and day <= term.moratorium_until)

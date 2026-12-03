"""Close and reopen a loan (data-model Loan.lifecycle). Closing needs a ledger balance of exactly
zero; the F02 account closes with it."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from django.db import transaction

from pfm.accounts.application import loan_port
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import Conflict, Problem
from pfm.identity.application.membership import Actor
from pfm.loans.application import core
from pfm.loans.application.errors import LoanNotAllowed
from pfm.loans.infrastructure.models import Loan


@transaction.atomic
def close(actor: Actor, audit: AuditActor, loan: Loan, on: dt.date | None = None) -> Loan:
    core.require_owner(actor)
    if loan.lifecycle != Loan.Lifecycle.ACTIVE:
        raise Conflict("This loan is already closed.")
    account = loan_port.system_loan_account(loan.financial_account_id)
    assert account is not None
    if core.balance(account) != Decimal(0):
        raise LoanNotAllowed("A loan can only be closed when nothing is outstanding.")
    day = on or core.today()
    loan_port.close_loan_account(actor, audit, account.id, day)
    loan.lifecycle = Loan.Lifecycle.CLOSED
    loan.closed_on = day
    loan.save()
    if loan.recurring_item_id is not None:
        from pfm.loans.application import emi_schedule

        emi_schedule.end(actor, audit, loan)
    record_audit(audit, "close", "loan", loan.id, after={"closed_on": day.isoformat()})
    return loan


@transaction.atomic
def reopen(actor: Actor, audit: AuditActor, loan: Loan, reason: str) -> Loan:
    core.require_owner(actor)
    if not reason.strip():
        raise Problem("Say why you are reopening this loan.")
    if loan.lifecycle == Loan.Lifecycle.ACTIVE:
        raise Conflict("This loan is already open.")
    if loan.lifecycle == Loan.Lifecycle.REFINANCED:
        raise LoanNotAllowed("A refinanced loan is reopened by undoing the refinance.")
    loan_port.reopen_loan_account(loan.financial_account_id)
    loan.lifecycle = Loan.Lifecycle.ACTIVE
    loan.closed_on = None
    loan.save()
    record_audit(audit, "reopen", "loan", loan.id, after={"reason": reason})
    return loan

"""Disbursals: the lender paying out (US1, US8). Posted through named templates; never inferred."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from django.db import transaction

from pfm.accounts.application import loan_port
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import loan_port as ledger_port
from pfm.loans.application import core
from pfm.loans.application.errors import LoanNotAllowed
from pfm.loans.infrastructure.models import Disbursal, Loan


@transaction.atomic
def record_disbursal(
    actor: Actor,
    audit: AuditActor,
    loan: Loan,
    account: loan_port.LoanAccount,
    *,
    on: dt.date,
    amount: Decimal,
    recipient_kind: str,
    recipient_financial_account_id: uuid.UUID | None = None,
    recipient_person_id: uuid.UUID | None = None,
    soa_row_id: uuid.UUID | None = None,
) -> Disbursal:
    core.require_owner(actor)
    if recipient_kind not in ("own_account", "party"):
        raise LoanNotAllowed("A refinance disbursal is recorded by recording the refinance.")
    if loan.kind == Loan.Kind.PRIVATE_GIVEN:
        raise LoanNotAllowed("Money lent is recorded as an advance, not a disbursal.")
    if amount <= 0:
        raise Problem("The amount must be above zero.")
    if loan.lifecycle != Loan.Lifecycle.ACTIVE:
        raise LoanNotAllowed("This loan is closed.")
    ctx = core.derived_ctx(audit, "loan_disbursal")
    money = core.money(amount, account)
    if recipient_kind == "own_account":
        if recipient_financial_account_id is None:
            raise Problem("Choose the account that received the money.")
        bank = loan_port.ledger_account_of(recipient_financial_account_id)
        if bank is None:
            raise Problem("Choose one of your accounts.")
        entry_id = ledger_port.post_disbursal_to_account(
            on, money, account.ledger_account_id, bank, ctx
        )
    else:
        if recipient_person_id is None:
            raise Problem("Say who was paid (the seller or builder).")
        entry_id = ledger_port.post_disbursal_to_party(on, money, account.ledger_account_id, ctx)
    row = Disbursal.objects.create(
        loan=loan,
        disbursal_date=on,
        amount=amount,
        recipient_kind=recipient_kind,
        recipient_financial_account_id=recipient_financial_account_id,
        recipient_person_id=recipient_person_id,
        entry_id=entry_id,
        soa_row_id=soa_row_id,
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "create",
        "loan_disbursal",
        row.id,
        after={"loan_id": str(loan.id), "amount": str(amount), "recipient_kind": recipient_kind},
    )
    return row  # type: ignore[no-any-return]

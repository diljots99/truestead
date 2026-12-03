"""Refinance and renewal: link a new loan to the one it replaced, atomically (US8, research R20)."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import replace
from decimal import Decimal

from django.db import transaction

from pfm.accounts.application import loan_port
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.money import Money
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import loan_port as ledger_port
from pfm.loans.application import core, lifecycle, pledges, read_models, register
from pfm.loans.application.errors import LoanNotAllowed
from pfm.loans.infrastructure.models import Disbursal, Loan, LoanLink


@transaction.atomic
def record_refinance(
    actor: Actor,
    audit: AuditActor,
    old: Loan,
    old_account: loan_port.LoanAccount,
    new_data: register.NewLoan,
    *,
    on: dt.date,
    kind: str = "refinance",
    topup_to_financial_account_id: uuid.UUID | None = None,
    topup: Decimal = Decimal(0),
    fees: Decimal = Decimal(0),
) -> tuple[Loan, LoanLink]:
    """One atomic posting: old loan cleared, new loan gross, top-up to the bank, fees as expense.
    Nothing but the fees counts as income or spending."""
    core.require_owner(actor)
    if kind not in LoanLink.Kind.values:
        raise Problem("That isn't a kind of link.")
    if old.lifecycle != Loan.Lifecycle.ACTIVE:
        raise LoanNotAllowed("The old loan is already closed.")
    cleared = read_models.outstanding_on(old, old_account, on)
    if cleared is None or cleared <= 0:
        raise LoanNotAllowed("The old loan's outstanding amount must be known and above zero.")
    if (topup > 0 or fees > 0) and topup_to_financial_account_id is None:
        raise Problem("Choose the account that received the top-up or paid the fees.")
    new, new_account = register.register_loan(
        actor, audit, replace(new_data, opening_outstanding=None, opening_date=None)
    )
    new.predecessor_loan_id = old.id
    new.save(update_fields=["predecessor_loan_id"])
    bank = (
        loan_port.ledger_account_of(topup_to_financial_account_id)
        if topup_to_financial_account_id
        else None
    )
    ccy = old_account.currency
    entry = ledger_port.post_refinance(
        on,
        cleared=Money(cleared, ccy),
        topup=Money(topup, ccy) if topup > 0 else None,
        fees=Money(fees, ccy) if fees > 0 else None,
        old_loan_ledger=old_account.ledger_account_id,
        new_loan_ledger=new_account.ledger_account_id,
        bank_ledger=bank,
        ctx=core.derived_ctx(audit, "loan_refinance"),
    )
    disb = Disbursal.objects.create(
        loan=new,
        disbursal_date=on,
        amount=cleared + topup,
        recipient_kind="refinance",
        recipient_financial_account_id=topup_to_financial_account_id,
        closes_loan_id=old.id,
        entry_id=entry,
        created_by=audit.actor_id,
    )
    link = LoanLink.objects.create(
        old_loan=old,
        new_loan=new,
        kind=kind,
        linked_on=on,
        disbursal=disb,
        created_by=audit.actor_id,
    )
    lifecycle.close(actor, audit, old, on)
    old.lifecycle = Loan.Lifecycle.REFINANCED
    old.save(update_fields=["lifecycle"])
    if old.kind == Loan.Kind.GOLD and kind == "renewal":
        pledges.renew_to(actor, audit, old, new, on)
    record_audit(
        audit,
        "link",
        "loan_link",
        link.id,
        after={"old": str(old.id), "new": str(new.id), "kind": kind},
    )
    return new, link


def history(loan: Loan) -> list[LoanLink]:
    """Every link touching this loan, oldest first."""
    from django.db.models import Q

    return list(
        LoanLink.objects.filter(Q(old_loan=loan) | Q(new_loan=loan)).order_by(
            "linked_on", "created_at"
        )
    )

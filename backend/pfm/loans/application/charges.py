"""Charges: processing fee, bounce, penal interest, late fee (US2, research R21)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from django.db import transaction
from django.db.models import Sum

from pfm.accounts.application import loan_port
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import loan_port as ledger_port
from pfm.ledger.application.loan_port import ChargeAmount
from pfm.loans.application import core
from pfm.loans.application.errors import LoanNotAllowed
from pfm.loans.infrastructure.models import Loan, LoanCharge


@transaction.atomic
def record_charge(
    actor: Actor,
    audit: AuditActor,
    loan: Loan,
    account: loan_port.LoanAccount,
    *,
    kind: str,
    charged_on: dt.date,
    amount: Decimal,
    tax_amount: Decimal = Decimal(0),
    from_financial_account_id: uuid.UUID | None = None,
    soa_row_id: uuid.UUID | None = None,
) -> LoanCharge:
    """A fee posted as an expense (and its tax as another). Never reduces the principal."""
    core.require_owner(actor)
    if kind not in LoanCharge.Kind.values:
        raise Problem("That isn't a kind of charge we know.")
    if amount <= 0 or tax_amount < 0:
        raise Problem("The charge must be above zero, and the tax can't be negative.")
    if loan.lifecycle != Loan.Lifecycle.ACTIVE:
        raise LoanNotAllowed("This loan is closed.")
    if from_financial_account_id is None:
        raise Problem("Choose the account the charge was taken from.")
    bank = loan_port.ledger_account_of(from_financial_account_id)
    if bank is None:
        raise Problem("Choose one of your accounts.")
    parts = [ChargeAmount(kind, amount)]
    if tax_amount > 0:
        parts.append(ChargeAmount("tax", tax_amount))
    entry_id = ledger_port.post_payment(
        charged_on,
        principal=Decimal(0),
        interest=Decimal(0),
        charges=parts,
        loan_ledger=account.ledger_account_id,
        from_ledger=bank,
        currency=account.currency,
        ctx=core.derived_ctx(audit, "loan_charge"),
        description=f"{kind.replace('_', ' ').capitalize()} on {account.nickname}",
    )
    row = LoanCharge.objects.create(
        loan=loan,
        kind=kind,
        charged_on=charged_on,
        amount=amount,
        tax_amount=tax_amount,
        entry_id=entry_id,
        soa_row_id=soa_row_id,
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "record",
        "loan_charge",
        row.id,
        after={"loan_id": str(loan.id), "kind": kind, "amount": str(amount)},
    )
    return row  # type: ignore[no-any-return]


def cost_summary(loan: Loan) -> dict[str, str]:
    """What the loan has cost beyond principal: charges and the tax on them, by kind."""
    totals: dict[str, Decimal] = {}
    for row in (
        LoanCharge.objects.filter(loan=loan)
        .values("kind")
        .annotate(a=Sum("amount"), t=Sum("tax_amount"))
    ):
        totals[row["kind"]] = Decimal(row["a"]) + Decimal(row["t"])
    return {kind: f"{value:.2f}" for kind, value in sorted(totals.items())}

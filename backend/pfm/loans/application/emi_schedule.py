"""Keep the loan's F01 recurring EMI item in step with its terms (research R5)."""

from __future__ import annotations

from decimal import Decimal

from pfm.audit.application.services import AuditActor
from pfm.identity.application.membership import Actor
from pfm.ledger.application import loan_port as ledger_port
from pfm.loans.application import core
from pfm.loans.infrastructure.models import Loan


def _wanted(loan: Loan) -> tuple[bool, Decimal | None]:
    """(should a recurring item exist, its amount). Interest-only and credit lines vary."""
    if loan.repayment_pattern == Loan.Pattern.NONE or loan.emi_day is None:
        return False, None
    if loan.repaying_financial_account_id is None or loan.kind == Loan.Kind.PRIVATE_GIVEN:
        return False, None
    if loan.repayment_pattern == Loan.Pattern.EMI:
        term = core.term_on(loan, core.today())
        amount = (
            Decimal(term.emi_amount) if term is not None and term.emi_amount is not None else None
        )
        return True, amount
    return True, None  # interest-only, bullet and drawdown: the amount varies


def sync(actor: Actor, audit: AuditActor, loan: Loan) -> None:
    """Create, change or end the EMI item so it matches the loan. Owner-run, idempotent."""
    from pfm.accounts.application import loan_port

    wanted, amount = _wanted(loan)
    if loan.lifecycle != Loan.Lifecycle.ACTIVE:
        wanted = False
    if not wanted:
        if loan.recurring_item_id is not None:
            end(actor, audit, loan)
        return
    account = loan_port.system_loan_account(loan.financial_account_id)
    assert account is not None and loan.emi_day is not None
    bank_ledger = loan_port.ledger_account_of(loan.repaying_financial_account_id)  # type: ignore[arg-type]
    assert bank_ledger is not None
    if loan.recurring_item_id is None:
        start = loan.start_date or core.today()
        loan.recurring_item_id = ledger_port.create_emi_item(
            actor,
            audit,
            name=f"EMI: {account.nickname}",
            currency=account.currency,
            amount=amount,
            from_ledger=bank_ledger,
            to_ledger=account.ledger_account_id,
            start_date=max(start, core.today()),
            anchor_day=loan.emi_day,
        )
        loan.save(update_fields=["recurring_item_id"])
    else:
        ledger_port.change_emi_item(
            actor, audit, loan.recurring_item_id, amount=amount, end_date=None
        )


def end(actor: Actor, audit: AuditActor, loan: Loan) -> None:
    if loan.recurring_item_id is not None:
        ledger_port.end_emi_item(actor, audit, loan.recurring_item_id)
        loan.recurring_item_id = None
        loan.save(update_fields=["recurring_item_id"])

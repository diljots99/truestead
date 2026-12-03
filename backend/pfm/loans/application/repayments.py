"""Repayments: match or post a payment, split it, keep the split correctable (US2, research R4).

Principal never becomes an expense: the only expense lines are interest and charges (SC-002).
A split verified or corrected later is a new row that supersedes the old one; rows are never edited.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from django.db import transaction

from pfm.accounts.application import loan_port
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import Conflict, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import loan_port as ledger_port
from pfm.ledger.application.loan_port import ChargeAmount
from pfm.loans.application import core, read_models
from pfm.loans.application.errors import InputsUnknown, LoanNotAllowed
from pfm.loans.domain import allocation, guidance
from pfm.loans.domain.allocation import AllocationError, Split
from pfm.loans.infrastructure.models import Loan, LoanCharge, PrivateLoanTerms, Repayment

EXPECTED_WINDOW_DAYS = 10


@dataclass(frozen=True)
class ChargeInput:
    kind: str
    amount: Decimal
    tax: Decimal = Decimal(0)


@dataclass(frozen=True)
class PaymentInput:
    paid_on: dt.date
    amount: Decimal
    kind: str = "emi"
    principal: Decimal | None = None
    interest: Decimal | None = None
    charges: list[ChargeInput] = field(default_factory=list)
    from_financial_account_id: uuid.UUID | None = None
    existing_entry_id: uuid.UUID | None = None
    payer_person_id: uuid.UUID | None = None
    payer_untracked: bool = False
    occurrence_date: dt.date | None = None
    expected_entry_id: uuid.UUID | None = None
    soa_row_id: uuid.UUID | None = None
    effect: str | None = None


def _charge_amounts(charges: list[ChargeInput]) -> list[ChargeAmount]:
    out = [ChargeAmount(c.kind, c.amount) for c in charges if c.amount > 0]
    tax = sum((c.tax for c in charges), start=Decimal(0))
    if tax > 0:
        out.append(ChargeAmount("tax", tax))
    return out


def derive_split(loan: Loan, account: loan_port.LoanAccount, data: PaymentInput) -> Split:
    """The split to record: the lender's figure when given, otherwise the platform's schedule."""
    charge_total = sum((c.amount + c.tax for c in data.charges), start=Decimal(0))
    if data.principal is not None and data.interest is not None:
        try:
            return allocation.check_split(
                data.amount, Split(data.principal, data.interest, charge_total)
            )
        except AllocationError as exc:
            raise Problem(str(exc)) from exc
    if data.kind == "interest_only":
        return Split(Decimal(0), data.amount - charge_total, charge_total)
    outstanding = read_models.outstanding_on(loan, account, data.paid_on)
    if loan.kind in (Loan.Kind.PRIVATE_TAKEN, Loan.Kind.PRIVATE_GIVEN):
        terms = PrivateLoanTerms.objects.filter(loan=loan).first()
        if outstanding is None or terms is None:
            raise InputsUnknown("Enter the principal and interest for this payment.")
        repayments = read_models.current_repayments(loan)
        since = repayments[-1].paid_on if repayments else (loan.start_date or account.open_date)
        accrued = guidance.accrued_interest(
            outstanding,
            Decimal(terms.interest_rate) if terms.interest_rate is not None else None,
            terms.interest_kind,
            since,
            data.paid_on,
        )
        return _private(data.amount, charge_total, accrued)
    term = core.term_on(loan, data.paid_on)
    if outstanding is None or term is None or term.effective_rate is None:
        raise InputsUnknown(
            "The outstanding amount or the rate isn't recorded, so the split can't be worked out. "
            "Enter the principal and interest from the lender."
        )
    repayments = [r for r in read_models.current_repayments(loan) if r.paid_on < data.paid_on]
    last = repayments[-1].paid_on if repayments else (loan.start_date or account.open_date)
    try:
        return allocation.split_by_schedule(
            data.amount,
            opening=outstanding,
            annual_rate=Decimal(term.effective_rate),
            method=loan.interest_method,
            last_date=min(last, data.paid_on),
            paid_on=data.paid_on,
            charges=charge_total,
        )
    except AllocationError as exc:
        raise Problem(str(exc)) from exc


def _private(amount: Decimal, charges: Decimal, accrued: Decimal | None) -> Split:
    base = allocation.interest_first(amount - charges, accrued or Decimal(0))
    return Split(base.principal, base.interest, charges)


def _auto_expected(loan: Loan, paid_on: dt.date, entry_credits_bank: bool) -> uuid.UUID | None:
    if loan.recurring_item_id is None or not entry_credits_bank:
        return None
    near = [
        e
        for e in ledger_port.expected_for_item(loan.recurring_item_id)
        if e.state == "upcoming" and abs((e.occurrence_date - paid_on).days) <= EXPECTED_WINDOW_DAYS
    ]
    return min(near, key=lambda e: abs((e.occurrence_date - paid_on).days)).id if near else None


@transaction.atomic
def record_repayment(
    actor: Actor,
    audit: AuditActor,
    loan: Loan,
    account: loan_port.LoanAccount,
    data: PaymentInput,
) -> Repayment:
    core.require_owner(actor)
    if loan.lifecycle != Loan.Lifecycle.ACTIVE:
        raise LoanNotAllowed("This loan is closed.")
    if data.amount <= 0:
        raise Problem("The payment must be above zero.")
    if data.kind not in Repayment.Kind.values or data.kind == "capitalisation":
        raise Problem("That isn't a kind of payment.")
    if data.payer_untracked and data.payer_person_id is None:
        raise Problem("Say who paid, so the loan can show their contribution.")
    split = derive_split(loan, account, data)
    charges = _charge_amounts(data.charges)
    ctx = core.derived_ctx(audit, "loan_repayment")
    bank_ledger = (
        loan_port.ledger_account_of(data.from_financial_account_id)
        if data.from_financial_account_id
        else None
    )
    given = loan.kind == Loan.Kind.PRIVATE_GIVEN
    if given:
        if bank_ledger is None:
            raise Problem("Choose the account the money came into.")
        entry_id = ledger_port.post_receivable_repayment(
            data.paid_on,
            principal=split.principal,
            interest=split.interest,
            currency=account.currency,
            receivable_ledger=account.ledger_account_id,
            bank_ledger=bank_ledger,
            ctx=ctx,
        )
        confirm_entry = entry_id
    elif data.existing_entry_id is not None:
        entry_id = ledger_port.split_bank_debit(
            actor,
            ctx,
            data.existing_entry_id,
            bank_ledger=bank_ledger,
            principal=split.principal,
            interest=split.interest,
            charges=charges,
            loan_ledger=account.ledger_account_id,
            currency=account.currency,
            reason=f"Loan payment on {account.nickname} split into principal, interest and charges",
        )
        confirm_entry = data.existing_entry_id
    else:
        if bank_ledger is None and not data.payer_untracked:
            raise Problem("Choose the account the payment came from, or say someone else paid.")
        entry_id = ledger_port.post_payment(
            data.paid_on,
            principal=split.principal,
            interest=split.interest,
            charges=charges,
            loan_ledger=account.ledger_account_id,
            from_ledger=None if data.payer_untracked else bank_ledger,
            currency=account.currency,
            ctx=ctx,
            untracked_payer=data.payer_untracked,
            payer_person_id=data.payer_person_id,
            description=f"{account.nickname} payment",
        )
        confirm_entry = entry_id
    expected = data.expected_entry_id or _auto_expected(
        loan, data.paid_on, bank_ledger is not None and not data.payer_untracked and not given
    )
    if expected is not None:
        try:
            ledger_port.confirm_expected(actor, audit, expected, confirm_entry)
        except Problem:
            expected = None
    row = Repayment.objects.create(
        loan=loan,
        entry_id=entry_id,
        paid_on=data.paid_on,
        kind=data.kind,
        principal_amount=split.principal,
        interest_amount=split.interest,
        charges_amount=split.charges,
        split_status="derived",
        payer_person_id=data.payer_person_id,
        payer_untracked=data.payer_untracked,
        occurrence_date=data.occurrence_date,
        expected_entry_id=expected,
        soa_row_id=data.soa_row_id,
        effect=data.effect,
        created_by=audit.actor_id,
    )
    for c in data.charges:
        if c.amount > 0:
            LoanCharge.objects.create(
                loan=loan,
                kind=c.kind if c.kind in LoanCharge.Kind.values else "other",
                charged_on=data.paid_on,
                amount=c.amount,
                tax_amount=c.tax,
                entry_id=entry_id,
                repayment=row,
                created_by=audit.actor_id,
            )
    record_audit(
        audit,
        "record",
        "loan_repayment",
        row.id,
        after={
            "loan_id": str(loan.id),
            "kind": data.kind,
            "principal": str(split.principal),
            "interest": str(split.interest),
            "charges": str(split.charges),
            "matched_expected": expected is not None,
        },
    )
    return row  # type: ignore[no-any-return]


@transaction.atomic
def correct_split(
    actor: Actor,
    audit: AuditActor,
    loan: Loan,
    account: loan_port.LoanAccount,
    repayment: Repayment,
    *,
    principal: Decimal,
    interest: Decimal,
    status: str = "derived",
    soa_row_id: uuid.UUID | None = None,
) -> Repayment:
    """Change how a payment splits between principal and interest. The old row stays; a new row
    supersedes it, and the ledger gets one linked Derived entry that moves the difference."""
    core.require_owner(actor)
    if repayment.loan_id != loan.id:
        raise Problem("That payment belongs to another loan.")
    if Repayment.objects.filter(supersedes=repayment).exists():
        raise Conflict("This split was already corrected. Correct the newer one.")
    if principal < 0 or interest < 0:
        raise Problem("A part of a payment can't be negative.")
    old_p, old_i = Decimal(repayment.principal_amount), Decimal(repayment.interest_amount)
    if principal + interest != old_p + old_i:
        raise Problem("Principal and interest must still add up to the same amount.")
    dp, di = principal - old_p, interest - old_i
    if dp != 0 or di != 0:
        if loan.kind == Loan.Kind.PRIVATE_GIVEN:  # credits: more principal means more credit
            moves = [
                (account.ledger_account_id, -dp, None),
                (ledger_port.income_ledger_id(), -di, "private_interest"),
            ]
        else:  # debits: more principal means more debit on the loan
            moves = [
                (account.ledger_account_id, dp, None),
                (ledger_port.expense_ledger_id(), di, "interest"),
            ]
        ledger_port.post_split_correction(
            repayment.paid_on,
            f"Split of {account.nickname} payment corrected",
            moves,
            repayment.entry_id,
            account.currency,
            actor,
            core.derived_ctx(audit, "split_correction"),
        )
    row = Repayment.objects.create(
        loan=loan,
        entry_id=repayment.entry_id,
        paid_on=repayment.paid_on,
        kind=repayment.kind,
        principal_amount=principal,
        interest_amount=interest,
        charges_amount=repayment.charges_amount,
        split_status=status,
        payer_person_id=repayment.payer_person_id,
        payer_untracked=repayment.payer_untracked,
        supersedes=repayment,
        expected_entry_id=repayment.expected_entry_id,
        occurrence_date=repayment.occurrence_date,
        soa_row_id=soa_row_id or repayment.soa_row_id,
        effect=repayment.effect,
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "verify" if status == "verified" else "correct",
        "loan_repayment",
        row.id,
        before={"principal": str(old_p), "interest": str(old_i)},
        after={"principal": str(principal), "interest": str(interest), "status": status},
    )
    return row  # type: ignore[no-any-return]


def list_repayments(loan: Loan) -> list[Repayment]:
    return read_models.current_repayments(loan)


def paid_this_year(loan: Loan, day: dt.date) -> Decimal:
    """Prepayments in the 12 months before `day`, for the lender's free-allowance rule."""
    start = day - dt.timedelta(days=365)
    return sum(
        (
            Decimal(r.principal_amount)
            for r in read_models.current_repayments(loan)
            if r.kind in ("part_payment", "foreclosure") and start < r.paid_on <= day
        ),
        start=Decimal(0),
    )

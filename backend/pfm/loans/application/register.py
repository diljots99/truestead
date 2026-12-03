"""Record a loan (US1): the F02 account, holders, first terms, opening outstanding."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from django.db import transaction

from pfm.accounts.application import holdings, loan_port, registration
from pfm.accounts.application.loan_port import LoanAccount
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.money import Money
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor
from pfm.loans.application import core
from pfm.loans.application import settings as loan_settings
from pfm.loans.domain.values import ChargeRule as _ChargeRule
from pfm.loans.infrastructure.models import Loan, LoanTermVersion


class ChargeRule:
    """A charge rule from the owner's input: a bad number is a plain-words refusal."""

    @staticmethod
    def from_json(raw: dict[str, object] | None) -> _ChargeRule:
        try:
            return _ChargeRule.from_json(raw)
        except ValueError as exc:
            raise Problem(f"The charge rule is wrong: {exc}.") from exc


PRIVATE = (Loan.Kind.PRIVATE_TAKEN, Loan.Kind.PRIVATE_GIVEN)


@dataclass(frozen=True)
class TermInput:
    effective_from: dt.date
    rate_kind: str = "fixed"
    fixed_rate: Decimal | None = None
    benchmark_name: str | None = None
    benchmark_value: Decimal | None = None
    spread: Decimal | None = None
    emi_amount: Decimal | None = None
    tenure_months: int | None = None
    change_kind: str = "initial"
    moratorium_until: dt.date | None = None
    note: str | None = None


@dataclass(frozen=True)
class NewLoan:
    kind: str
    nickname: str
    currency: str
    open_date: dt.date
    holders: list[holdings.RawShare]
    lender_institution_code: str | None = None
    lender_name: str | None = None  # a new institution, or the other party of a private loan
    lender_person_id: uuid.UUID | None = None
    account_number: str | None = None
    last4: str | None = None
    purpose: str | None = None
    sanctioned_amount: Decimal | None = None
    start_date: dt.date | None = None
    repayment_pattern: str = "emi"
    emi_day: int | None = None
    repaying_financial_account_id: uuid.UUID | None = None
    interest_method: str | None = None
    emi_rounding: str | None = None
    maturity_date: dt.date | None = None
    bullet_amount: Decimal | None = None
    credit_limit: Decimal | None = None
    limit_valid_to: dt.date | None = None
    prepayment_charge_rule: dict[str, object] = field(default_factory=dict)
    foreclosure_charge_rule: dict[str, object] = field(default_factory=dict)
    ltv_max_percent: Decimal | None = None
    ltv_warning_percent: Decimal | None = None
    terms: TermInput | None = None
    opening_outstanding: Decimal | None = None
    opening_date: dt.date | None = None


def _validate(data: NewLoan) -> None:
    if data.kind not in Loan.Kind.values:
        raise Problem("That isn't a kind of loan we know.")
    if data.repayment_pattern not in Loan.Pattern.values:
        raise Problem("Choose how the loan is repaid.")
    if data.emi_day is not None and not 1 <= data.emi_day <= 31:
        raise Problem("The EMI day is a day of the month, 1 to 31.")
    if data.kind in PRIVATE:
        if data.lender_person_id is None:
            raise Problem("Choose the person who lent or borrowed the money.")
    elif not (data.lender_institution_code or data.lender_name):
        raise Problem("Choose the lender, or enter a new one.")
    if data.opening_outstanding is not None and data.opening_outstanding < 0:
        raise Problem("The outstanding amount can't be negative.")
    for rule in (data.prepayment_charge_rule, data.foreclosure_charge_rule):
        ChargeRule.from_json(rule)  # raises on a malformed number
    if data.interest_method not in (None, "monthly_reducing", "daily_actual_365"):
        raise Problem("Choose monthly reducing or daily balance.")
    if data.emi_rounding not in (None, "nearest", "up"):
        raise Problem("EMI rounding is nearest or up.")


def add_term(
    loan: Loan, data: TermInput, audit: AuditActor, supersedes: LoanTermVersion | None = None
) -> LoanTermVersion:
    rate = core.effective_rate(data.rate_kind, data.fixed_rate, data.benchmark_value, data.spread)
    if data.rate_kind not in ("fixed", "floating"):
        raise Problem("The rate is fixed or floating.")
    if data.rate_kind == "floating" and not data.benchmark_name:
        raise Problem("Name the benchmark the rate follows, for example repo.")
    for value in (data.fixed_rate, data.benchmark_value, data.spread, rate):
        if value is not None and not Decimal(0) <= value <= Decimal(100):
            raise Problem("Rates are percentages from 0 to 100.")
    if data.emi_amount is not None and data.emi_amount <= 0:
        raise Problem("The EMI must be above zero.")
    if data.tenure_months is not None and data.tenure_months <= 0:
        raise Problem("The remaining tenure must be at least one month.")
    version = LoanTermVersion.objects.create(
        loan=loan,
        effective_from=data.effective_from,
        rate_kind=data.rate_kind,
        fixed_rate=data.fixed_rate,
        benchmark_name=data.benchmark_name,
        benchmark_value=data.benchmark_value,
        spread=data.spread,
        effective_rate=rate,
        emi_amount=data.emi_amount,
        tenure_months_remaining=data.tenure_months,
        change_kind=data.change_kind,
        moratorium_until=data.moratorium_until,
        supersedes=supersedes,
        note=data.note,
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "create",
        "loan_term_version",
        version.id,
        after={
            "loan_id": str(loan.id),
            "effective_from": data.effective_from.isoformat(),
            "change_kind": data.change_kind,
            "effective_rate": str(rate) if rate is not None else None,
            "emi_amount": str(data.emi_amount) if data.emi_amount is not None else None,
        },
    )
    return version  # type: ignore[no-any-return]


@transaction.atomic
def register_loan(actor: Actor, audit: AuditActor, data: NewLoan) -> tuple[Loan, LoanAccount]:
    core.require_owner(actor)
    _validate(data)
    defaults = loan_settings.get()
    given = data.kind == Loan.Kind.PRIVATE_GIVEN
    outstanding = (
        Money(data.opening_outstanding, data.currency)
        if data.opening_outstanding is not None
        else None
    )
    lender_name = data.lender_name
    if data.kind in PRIVATE:
        assert data.lender_person_id is not None
        lender_name = lender_name or ledger_port_person(data.lender_person_id)
    registered = registration.register(
        actor,
        audit,
        registration.Registration(
            type=loan_port.TYPE_RECEIVABLE if given else loan_port.TYPE_LOAN,
            nickname=data.nickname,
            currency=data.currency,
            open_date=data.open_date,
            holders=data.holders,
            institution_code=data.lender_institution_code,
            new_institution_name=None if data.lender_institution_code else lender_name,
            account_number=data.account_number,
            last4=data.last4,
            opening_balance=outstanding,
            opening_balance_date=data.opening_date or data.open_date,
        ),
        core.inferred_ctx(audit),
    )
    account = registered.account
    loan = Loan.objects.create(
        financial_account_id=account.id,
        kind=data.kind,
        purpose=data.purpose,
        lender_institution_code=data.lender_institution_code,
        lender_person_id=data.lender_person_id,
        sanctioned_amount=data.sanctioned_amount,
        start_date=data.start_date,
        repayment_pattern=data.repayment_pattern,
        emi_day=data.emi_day,
        repaying_financial_account_id=data.repaying_financial_account_id,
        interest_method=data.interest_method or defaults.default_interest_method,
        emi_rounding=data.emi_rounding or defaults.default_emi_rounding,
        maturity_date=data.maturity_date,
        bullet_amount=data.bullet_amount,
        credit_limit=data.credit_limit,
        limit_valid_to=data.limit_valid_to,
        prepayment_charge_rule=ChargeRule.from_json(data.prepayment_charge_rule).to_json(),
        foreclosure_charge_rule=ChargeRule.from_json(data.foreclosure_charge_rule).to_json(),
        ltv_max_percent=data.ltv_max_percent,
        ltv_warning_percent=data.ltv_warning_percent,
        created_by=audit.actor_id,
    )
    if data.terms is not None:
        add_term(loan, data.terms, audit)
    record_audit(
        audit,
        "create",
        "loan",
        loan.id,
        after={
            "kind": data.kind,
            "nickname": data.nickname,
            "financial_account_id": str(account.id),
            "outstanding_known": outstanding is not None,
        },
    )
    from pfm.loans.application import emi_schedule

    emi_schedule.sync(actor, audit, loan)
    return loan, loan_port.system_loan_account(account.id)  # type: ignore[return-value]


def ledger_port_person(person_id: uuid.UUID) -> str:
    return loan_port.person_name(person_id) or "Private lender"


@transaction.atomic
def update_loan(actor: Actor, audit: AuditActor, loan: Loan, changes: dict[str, object]) -> Loan:
    """Change the descriptive fields of a loan (not its terms: those are versions)."""
    core.require_owner(actor)
    editable = {
        "purpose",
        "sanctioned_amount",
        "start_date",
        "emi_day",
        "repaying_financial_account_id",
        "interest_method",
        "emi_rounding",
        "maturity_date",
        "bullet_amount",
        "credit_limit",
        "limit_valid_to",
        "ltv_max_percent",
        "ltv_warning_percent",
    }
    before = {k: str(getattr(loan, k)) for k in changes if k in editable}
    for key, value in changes.items():
        if key in editable:
            setattr(loan, key, value)
        elif key in ("prepayment_charge_rule", "foreclosure_charge_rule"):
            setattr(loan, key, ChargeRule.from_json(value).to_json())  # type: ignore[arg-type]
            before[key] = "changed"
    loan.save()
    record_audit(
        audit,
        "change_terms",
        "loan",
        loan.id,
        before=before,
        after={k: str(v) for k, v in changes.items()},
    )
    from pfm.loans.application import emi_schedule

    emi_schedule.sync(actor, audit, loan)
    return loan

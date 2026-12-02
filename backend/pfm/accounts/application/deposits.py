"""DepositService: fixed and recurring deposits as accounts with terms (FR-027 to FR-031, R9).

Each multi-step operation is one transaction and is audited. Money moves only through the
ledger: funding and payout are transfers, interest is income with the tax recorded apart, and a
penalty is a fee. F02 never accrues interest that has not been paid; the maturity value is a
projection kept apart from the balance.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db import transaction

from pfm.accounts.application import accounts, balances, holdings, registration
from pfm.accounts.application.errors import OwnerOnly
from pfm.accounts.domain import deposits as rules
from pfm.accounts.infrastructure import repositories
from pfm.accounts.infrastructure.models import DepositTerms, FinancialAccount
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.money import Money
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import accounts_port, recurring, transactions
from pfm.ledger.application.posting import PostingContext

PAISA = Decimal("0.01")
MONEY_ACCOUNTS = {"savings", "current", "salary", "cash_wallet", "prepaid_wallet"}
TYPE_OF = {"fd": FinancialAccount.Type.FIXED_DEPOSIT, "rd": FinancialAccount.Type.RECURRING_DEPOSIT}


@dataclass(frozen=True)
class TermsInput:
    rate_pct: Decimal
    start_date: dt.date
    linked_account_id: uuid.UUID
    principal: Money | None = None
    instalment: Money | None = None
    compounding: str = "quarterly"
    payout: str = "cumulative"
    tenure_months: int | None = None
    tenure_days: int | None = None
    maturity_date: dt.date | None = None
    auto_renew: str = "none"


@dataclass(frozen=True)
class OpenRequest:
    kind: str
    nickname: str
    holders: list[holdings.RawShare]
    terms: TermsInput
    institution_code: str | None = None
    custom_institution_id: uuid.UUID | None = None
    account_number: str | None = None
    existing: bool = False
    existing_balance: Money | None = None


def _owner(actor: Actor) -> None:
    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to manage deposits.")


def _money_account(actor: Actor, account_id: uuid.UUID, role: str) -> FinancialAccount:
    account = accounts.get_account(actor, account_id)
    if account.type not in MONEY_ACCOUNTS:
        raise Problem(f"The {role} must be a savings, current, salary, cash or prepaid account.")
    if account.state == FinancialAccount.State.CLOSED:
        raise Problem(f"The {role} is closed.")
    return account


def _terms(kind: str, t: TermsInput, currency: str) -> tuple[dt.date, int | None, int | None]:
    """Validate the terms; the maturity date, derived from the tenure when not given."""
    if t.compounding not in rules.COMPOUNDINGS:
        raise Problem("Compounding is monthly, quarterly, half-yearly, yearly or simple.")
    if t.payout not in rules.PAYOUTS or t.auto_renew not in rules.AUTO_RENEW:
        raise Problem("That interest payout or renewal choice isn't one we know.")
    if t.rate_pct <= 0 or t.rate_pct > 100:
        raise Problem("The interest rate is a percentage a year above 0 and up to 100.")
    amount = t.principal if kind == "fd" else t.instalment
    if amount is None or not amount.is_positive():
        raise Problem("Enter the principal." if kind == "fd" else "Enter the monthly instalment.")
    if amount.currency != currency:
        raise Problem(f"The amount must be in {currency}, the linked account's currency.")
    if kind == "fd" and t.instalment is not None:
        raise Problem("A fixed deposit has a principal, not an instalment.")
    if kind == "rd" and (t.principal is not None or t.payout != "cumulative"):
        raise Problem("A recurring deposit has monthly instalments and pays out at maturity.")
    try:
        if t.maturity_date is not None:
            if t.maturity_date <= t.start_date:
                raise rules.DepositRuleError("The maturity date must be after the start date.")
            return t.maturity_date, t.tenure_months, t.tenure_days
        if t.tenure_months is None and t.tenure_days is None:
            raise rules.DepositRuleError("Give the tenure or the maturity date.")
        months, days = t.tenure_months or 0, t.tenure_days or 0
        return rules.maturity_date(t.start_date, months, days), months, days
    except rules.DepositRuleError as exc:
        raise Problem(str(exc)) from exc


def _projection(terms: DepositTerms) -> dict[str, Any]:
    """The expected maturity value, labelled with the assumptions behind it (terms are validated
    when the deposit is opened, so the calculation can't be refused here)."""
    if terms.kind == DepositTerms.Kind.FD:
        result = rules.fd_projection(
            Decimal(terms.principal or 0),
            Decimal(terms.rate_pct),
            terms.compounding,
            terms.start_date,
            terms.maturity_date,
        )
    else:
        result = rules.rd_projection(
            Decimal(terms.instalment or 0),
            Decimal(terms.rate_pct),
            terms.start_date,
            terms.maturity_date,
        )
    shown = result.maturity_amount.quantize(PAISA, rounding=ROUND_HALF_UP)
    return {
        "label": "Projection",
        "maturity_date": terms.maturity_date.isoformat(),
        "maturity_amount": balances.money_json(Money(shown, terms.account.currency)),
        "rate_pct": f"{Decimal(terms.rate_pct):f}",
        "compounding": terms.compounding,
        "method": result.method,
    }


def terms_json(terms: DepositTerms) -> dict[str, Any]:
    currency = terms.account.currency

    def money(value: Decimal | None) -> dict[str, str] | None:
        return None if value is None else balances.money_json(Money(value, currency))

    return {
        "principal": money(terms.principal),
        "instalment": money(terms.instalment),
        "rate_pct": f"{Decimal(terms.rate_pct):f}",
        "compounding": terms.compounding,
        "payout": terms.payout,
        "start_date": terms.start_date.isoformat(),
        "tenure_months": terms.tenure_months,
        "tenure_days": terms.tenure_days,
        "maturity_date": terms.maturity_date.isoformat(),
        "linked_account_id": str(terms.linked_account_id),
        "auto_renew": terms.auto_renew,
    }


def get_terms(actor: Actor, account_id: uuid.UUID) -> DepositTerms:
    account = accounts.get_account(actor, account_id)
    terms: DepositTerms | None = (
        DepositTerms.objects.select_related("account").filter(account=account).first()
    )
    if terms is None:
        raise NotVisible("That account isn't a deposit.")
    return terms


def deposit_json(actor: Actor, terms: DepositTerms) -> dict[str, Any]:
    gross, tds = accounts_port.interest_totals(terms.account_id)
    currency = terms.account.currency
    return {
        "account": accounts.account_detail(
            actor,
            repositories.accounts().get(id=terms.account_id),
            as_of=None,
            basis="responsibility",
        ),
        "terms": terms_json(terms),
        "interest_credited_to_date": balances.money_json(Money(gross, currency)),
        "tds_to_date": balances.money_json(Money(tds, currency)),
        "projection": _projection(terms),
        "predecessor_id": str(terms.predecessor_id) if terms.predecessor_id else None,
        "recurring_item_id": str(terms.recurring_item_id) if terms.recurring_item_id else None,
    }


def _open(
    actor: Actor,
    audit: AuditActor,
    req: OpenRequest,
    ctx: PostingContext,
    *,
    predecessor: FinancialAccount | None = None,
) -> DepositTerms:
    """Register the deposit account and its terms, and set up its funding. No money moves for an
    existing deposit (it opens with a balance) or for a renewal (the caller transfers)."""
    _owner(actor)
    if req.kind not in TYPE_OF:
        raise Problem("A deposit is a fixed deposit (fd) or a recurring deposit (rd).")
    linked = _money_account(actor, req.terms.linked_account_id, "linked account")
    maturity, months, days = _terms(req.kind, req.terms, linked.currency)
    if req.existing and (req.kind != "fd" or predecessor is not None):
        raise Problem("Only a fixed deposit that already exists can be added with its balance.")
    if req.existing and (req.existing_balance is None or not req.existing_balance.is_positive()):
        raise Problem("Enter what the deposit holds today.")
    today = holdings.today()
    opening = req.existing_balance if req.existing else Money(0, linked.currency)
    registered = registration.register(
        actor,
        audit,
        registration.Registration(
            type=TYPE_OF[req.kind],
            nickname=req.nickname,
            currency=linked.currency,
            open_date=req.terms.start_date,
            holders=req.holders,
            institution_code=req.institution_code,
            custom_institution_id=req.custom_institution_id,
            account_number=req.account_number,
            opening_balance=opening,
            opening_balance_date=today if req.existing else None,
        ),
        ctx,
    )
    account = registered.account
    t = req.terms
    terms: DepositTerms = DepositTerms.objects.create(
        account=account,
        kind=req.kind,
        principal=t.principal.amount if t.principal else None,
        instalment=t.instalment.amount if t.instalment else None,
        instalment_frequency="monthly" if req.kind == "rd" else None,
        rate_pct=t.rate_pct,
        compounding=t.compounding,
        payout=t.payout,
        start_date=t.start_date,
        tenure_months=months,
        tenure_days=days,
        maturity_date=maturity,
        linked_account=linked,
        auto_renew=t.auto_renew,
        predecessor=predecessor,
        created_by=audit.actor_id,
    )
    if req.kind == "fd" and not req.existing and predecessor is None:
        assert t.principal is not None
        transactions.record(
            transactions.TransactionRequest(
                kind="transfer",
                date=t.start_date,
                description=f"Fixed deposit funding: {account.nickname}",
                amount=t.principal,
                from_account_id=linked.ledger_account_id,
                to_account_id=account.ledger_account_id,
            ),
            actor,
            ctx,
        )
    if req.kind == "rd":
        assert t.instalment is not None
        item = recurring.create(
            recurring.RecurringRequest(
                name=f"Recurring deposit: {account.nickname}",
                kind="transfer",
                currency=linked.currency,
                frequency="monthly",
                start_date=t.start_date,
                amount=t.instalment,
                from_account_id=linked.ledger_account_id,
                to_account_id=account.ledger_account_id,
                anchor_day=t.start_date.day,
                end_date=maturity,
            ),
            actor,
            audit,
        )
        terms.recurring_item_id = item.id
        terms.save()
    record_audit(
        audit,
        "create",
        "deposit",
        account.id,
        after={
            "kind": req.kind,
            "rate_pct": str(t.rate_pct),
            "maturity_date": maturity.isoformat(),
            "existing": req.existing,
            "linked_account_id": str(linked.id),
            "predecessor_id": str(predecessor.id) if predecessor else None,
        },
    )
    return terms


@transaction.atomic
def open_deposit(
    actor: Actor, audit: AuditActor, req: OpenRequest, ctx: PostingContext
) -> DepositTerms:
    return _open(actor, audit, req, ctx)


def _interest_context(audit: AuditActor, terms: DepositTerms, action: str) -> PostingContext:
    return PostingContext(
        actor=audit,
        relocate_locked=True,
        source_ref_extra={"deposit_id": str(terms.account_id), "action": action},
    )


def _live(terms: DepositTerms) -> None:
    if terms.account.state == FinancialAccount.State.CLOSED:
        raise Conflict("This deposit is closed.")


@transaction.atomic
def interest_credit(
    actor: Actor,
    audit: AuditActor,
    terms: DepositTerms,
    *,
    on: dt.date,
    gross: Money,
    tds: Money | None,
) -> list[uuid.UUID]:
    """Record interest the bank paid: income for the gross amount, the tax apart, the rest into
    the deposit (cumulative) or the linked account."""
    _owner(actor)
    _live(terms)
    currency = terms.account.currency
    tax = tds or Money(0, currency)
    if gross.currency != currency or tax.currency != currency:
        raise Problem(f"Interest and tax must be in {currency}.")
    if on < terms.start_date or on > holdings.today():
        raise Problem("The interest date is between the deposit's start and today.")
    receiving = (
        terms.account.ledger_account_id
        if terms.payout == DepositTerms.Payout.CUMULATIVE
        else terms.linked_account.ledger_account_id
    )
    if not gross.is_positive() or tax.amount < 0 or tax.amount > gross.amount:
        raise Problem("Interest is above zero, and the tax is between zero and the interest.")
    entry_id = accounts_port.post_interest_credit(
        actor,
        on=on,
        gross=gross,
        tds=tax,
        receiving_ledger_id=receiving,
        category_id=accounts_port.default_interest_category_id(),
        description=f"Interest on {terms.account.nickname}",
        ctx=_interest_context(audit, terms, "interest_credit"),
    )
    record_audit(
        audit,
        "interest_credit",
        "deposit",
        terms.account_id,
        after={"gross": gross.as_string(), "tds": tax.as_string(), "entry_id": str(entry_id)},
    )
    return [entry_id]


def _close(terms: DepositTerms, on: dt.date, actor: Actor, audit: AuditActor) -> None:
    account = terms.account
    account.state = FinancialAccount.State.CLOSED
    account.close_date = on
    account.save()
    accounts_port.close_account(account.ledger_account_id)
    if terms.recurring_item_id is not None:
        recurring.end(recurring.get_item(actor, terms.recurring_item_id), actor, audit)


def _balance(terms: DepositTerms, on: dt.date) -> Money:
    return accounts_port.balances([terms.account.ledger_account_id], on)[
        terms.account.ledger_account_id
    ]


def _settle(
    actor: Actor,
    audit: AuditActor,
    terms: DepositTerms,
    on: dt.date,
    payout: Money,
    tds: Money,
    description: str,
) -> list[uuid.UUID]:
    """Post the final interest or the penalty so the deposit holds exactly what was paid out."""
    balance = _balance(terms, on)
    try:
        closing = rules.closing(balance.amount, payout.amount, tds.amount)
    except rules.DepositRuleError as exc:
        raise Problem(str(exc)) from exc
    currency = terms.account.currency
    ledger = terms.account.ledger_account_id
    posted: list[uuid.UUID] = []
    if closing.kind == "final_interest":
        posted.append(
            accounts_port.post_interest_credit(
                actor,
                on=on,
                gross=Money(closing.amount, currency),
                tds=tds,
                receiving_ledger_id=ledger,
                category_id=accounts_port.default_interest_category_id(),
                description=f"Final interest on {description}",
                ctx=_interest_context(audit, terms, "final_interest"),
            )
        )
    elif closing.kind == "penalty":
        posted.append(
            accounts_port.post_transfer_fee(
                actor,
                on=on,
                amount=Money(closing.amount, currency),
                category_id=accounts_port.penalty_category_id(),
                description=f"Premature closure penalty on {description}",
                ctx=_interest_context(audit, terms, "penalty"),
                charged_to_ledger_id=ledger,
            )
        )
    return posted


@transaction.atomic
def mature(
    actor: Actor,
    audit: AuditActor,
    terms: DepositTerms,
    *,
    on: dt.date,
    payout: Money,
    tds: Money | None,
    premature: bool,
    payout_account_id: uuid.UUID | None,
    ctx: PostingContext,
) -> list[uuid.UUID]:
    """Close a deposit at maturity or early: final interest or a penalty, then the payout as a
    transfer, then the deposit is closed."""
    _owner(actor)
    _live(terms)
    currency = terms.account.currency
    tax = tds or Money(0, currency)
    if payout.currency != currency or tax.currency != currency:
        raise Problem(f"The payout and tax must be in {currency}.")
    if on < terms.start_date or on > holdings.today():
        raise Problem("The closing date is between the deposit's start and today.")
    if premature and on >= terms.maturity_date:
        raise Problem("This is on or after the maturity date, so it isn't a premature closure.")
    if not premature and on < terms.maturity_date:
        raise Problem("This is before the maturity date. Choose premature closure.")
    target = _money_account(actor, payout_account_id or terms.linked_account_id, "payout account")
    posted = _settle(actor, audit, terms, on, payout, tax, terms.account.nickname)
    if payout.is_positive():
        moved = transactions.record(
            transactions.TransactionRequest(
                kind="transfer",
                date=on,
                description=f"Payout from {terms.account.nickname}",
                amount=payout,
                from_account_id=terms.account.ledger_account_id,
                to_account_id=target.ledger_account_id,
            ),
            actor,
            ctx,
        )
        posted.append(moved.id)
    _close(terms, on, actor, audit)
    record_audit(
        audit,
        "close",
        "deposit",
        terms.account_id,
        after={
            "premature": premature,
            "payout": payout.as_string(),
            "tds": tax.as_string(),
            "entries": [str(i) for i in posted],
        },
    )
    return posted


@transaction.atomic
def renew(
    actor: Actor,
    audit: AuditActor,
    old: DepositTerms,
    *,
    on: dt.date,
    terms: TermsInput,
    nickname: str | None,
    ctx: PostingContext,
) -> DepositTerms:
    """Renew into a successor fixed deposit funded from the old one, and close the old one. Any
    balance not carried over is paid to the linked account."""
    _owner(actor)
    _live(old)
    if old.kind != DepositTerms.Kind.FD:
        raise Problem("Only a fixed deposit is renewed.")
    if terms.principal is None or terms.start_date != on:
        raise Problem("The new deposit starts on the renewal date and needs a principal.")
    balance = _balance(old, on)
    if terms.principal.currency != balance.currency or terms.principal.amount > balance.amount:
        raise Conflict(
            f"The new principal can't be more than the {balance.display()} this deposit holds."
        )
    shares: list[holdings.RawShare] = [
        (s.person_id, s.legal_pct, s.responsibility_pct)
        for s in holdings.shares_for(old.account_id, on)
    ]
    successor = _open(
        actor,
        audit,
        OpenRequest(
            kind="fd",
            nickname=nickname or f"{old.account.nickname} (renewed)",
            holders=shares,
            terms=terms,
            institution_code=old.account.institution_id,
            custom_institution_id=old.account.custom_institution_id,
        ),
        ctx,
        predecessor=old.account,
    )
    ledger = old.account.ledger_account_id
    transactions.record(
        transactions.TransactionRequest(
            kind="transfer",
            date=on,
            description=f"Renewal into {successor.account.nickname}",
            amount=terms.principal,
            from_account_id=ledger,
            to_account_id=successor.account.ledger_account_id,
        ),
        actor,
        ctx,
    )
    left = balance - terms.principal
    if left.is_positive():
        transactions.record(
            transactions.TransactionRequest(
                kind="transfer",
                date=on,
                description=f"Interest paid out on renewal of {old.account.nickname}",
                amount=left,
                from_account_id=ledger,
                to_account_id=old.linked_account.ledger_account_id,
            ),
            actor,
            ctx,
        )
    old.account.successor_id = successor.account_id
    _close(old, on, actor, audit)
    record_audit(
        audit,
        "renew",
        "deposit",
        old.account_id,
        after={"successor_id": str(successor.account_id), "principal": terms.principal.as_string()},
    )
    return successor

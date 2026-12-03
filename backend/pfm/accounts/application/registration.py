"""AccountRegistrationService: register a real-world account in one transaction (T036).

It creates the backing ledger account, the encrypted number, the card details, the first holding
version and, when given, the opening balance, then writes one audit record. If any step fails,
nothing is kept.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field

from django.db import transaction

from pfm.accounts.application import events as account_events
from pfm.accounts.application import holdings
from pfm.accounts.application.errors import OwnerOnly
from pfm.accounts.domain.numbers import (
    InvalidAccountNumber,
    last4_of,
    normalise_number,
    valid_last4,
)
from pfm.accounts.infrastructure import crypto, repositories
from pfm.accounts.infrastructure.models import CreditCardDetails, FinancialAccount
from pfm.audit.application.services import AuditActor, record_audit
from pfm.common import events
from pfm.common.ids import uuid7
from pfm.common.money import Money
from pfm.common.problems import Conflict, Problem
from pfm.identity.application.membership import Actor, current_tenant
from pfm.ledger.application import accounts_port, opening
from pfm.ledger.application.posting import PostingContext

NO_STATEMENTS = {
    FinancialAccount.Type.CASH_WALLET,
    FinancialAccount.Type.FIXED_DEPOSIT,
    FinancialAccount.Type.RECURRING_DEPOSIT,
    FinancialAccount.Type.LOAN,  # a loan has statements of account (F05), not bank statements
    FinancialAccount.Type.LOAN_RECEIVABLE,
}


@dataclass(frozen=True)
class Registration:
    type: str
    nickname: str
    currency: str
    open_date: dt.date
    holders: list[holdings.RawShare]
    institution_code: str | None = None
    custom_institution_id: uuid.UUID | None = None
    new_institution_name: str | None = None
    account_number: str | None = None
    last4: str | None = None
    opening_balance: Money | None = None
    opening_balance_date: dt.date | None = None
    credit_limit: Money | None = None
    card_network: str | None = None
    statements_expected: bool | None = None
    notes: str | None = None


@dataclass
class Registered:
    account: FinancialAccount
    warnings: list[dict[str, str]] = field(default_factory=list)


def default_statements_expected(type_: str) -> bool:
    """Savings, current, salary, card and prepaid wallets have statements; cash and deposits not."""
    return type_ not in NO_STATEMENTS


def resolve_institution(reg: Registration, created_by: str) -> tuple[str | None, uuid.UUID | None]:
    given = [
        x for x in (reg.institution_code, reg.custom_institution_id, reg.new_institution_name) if x
    ]
    if len(given) > 1:
        raise Problem("Choose one institution, or enter a new one, not several.")
    if not given:
        if reg.type == FinancialAccount.Type.CASH_WALLET:
            return None, None
        raise Problem("Choose the bank or institution, or enter a new one.")
    if reg.institution_code:
        if repositories.institution_by_code(reg.institution_code) is None:
            raise Problem(
                "That institution isn't in the list. Choose another, or enter it as a new one."
            )
        return reg.institution_code, None
    if reg.custom_institution_id:
        if not repositories.custom_institution_exists(reg.custom_institution_id):
            raise Problem("That institution isn't in your list.")
        return None, reg.custom_institution_id
    name = (reg.new_institution_name or "").strip()
    if not name:
        raise Problem("Enter the institution's name.")
    existing = repositories.custom_institution_named(name)
    return None, (existing or repositories.create_custom_institution(name, created_by)).id


def _validate_basics(reg: Registration, open_limit: dt.date) -> None:
    if reg.type not in FinancialAccount.Type.values:
        raise Problem("That isn't a type of account we know.")
    if not reg.nickname.strip():
        raise Problem("Give the account a nickname, like 'HDFC Savings'.")
    if reg.open_date > open_limit:
        raise Problem("The opening date can't be in the future.")
    if reg.type == FinancialAccount.Type.CREDIT_CARD:
        if reg.credit_limit is None:
            raise Problem("Enter the card's credit limit.")
        if reg.credit_limit.currency != reg.currency or reg.credit_limit.amount < 0:
            raise Problem("The credit limit must be zero or more, in the card's currency.")
    elif reg.credit_limit is not None or reg.card_network:
        raise Problem("A credit limit and network are only for credit cards.")


def _opening(reg: Registration) -> tuple[bool, Money | None]:
    """(is the opening balance known, amount to post). Zero is known and posts nothing."""
    if reg.opening_balance is None:
        return False, None
    if reg.opening_balance.currency != reg.currency:
        raise Problem(f"The opening balance must be in {reg.currency}, the account's currency.")
    if reg.opening_balance.amount < 0:
        raise Problem("An opening balance can't be negative. For a card, enter the amount owed.")
    return True, (reg.opening_balance if reg.opening_balance.amount > 0 else None)


@transaction.atomic
def register(actor: Actor, audit: AuditActor, reg: Registration, ctx: PostingContext) -> Registered:
    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to add accounts.")
    today = holdings.today()
    _validate_basics(reg, today)
    nickname = reg.nickname.strip()
    if repositories.nickname_taken(nickname):
        raise Conflict(
            f"You already have an account called {nickname}. Choose a different nickname."
        )
    known, to_post = _opening(reg)
    institution_code, custom_id = resolve_institution(reg, audit.actor_id)

    account_id = uuid7()
    keyring = None
    protected = None
    last4 = None
    if reg.account_number:
        try:
            normal = normalise_number(reg.account_number)
            if reg.last4 is not None and last4_of(normal) != reg.last4:
                raise InvalidAccountNumber(
                    "The last four digits don't match the account number you entered."
                )
        except InvalidAccountNumber as exc:
            raise Problem(str(exc)) from exc
        keyring = crypto.load_keyring()
        protected = crypto.protect_number(keyring, current_tenant().id, account_id, normal)
        last4 = protected.last4
    elif reg.last4:
        try:
            last4 = valid_last4(reg.last4)
        except InvalidAccountNumber as exc:
            raise Problem(str(exc)) from exc
    duplicates = repositories.possible_duplicates(
        type=reg.type,
        institution_code=institution_code,
        custom_institution_id=custom_id,
        number_index=protected.index if protected else None,
        last4=last4,
    )

    backing = accounts_port.create_backing_account(
        name=nickname,
        type="liability"
        if reg.type in (FinancialAccount.Type.CREDIT_CARD, FinancialAccount.Type.LOAN)
        else "asset",
        currency=reg.currency,
        external_ref=account_id,
    )
    account = FinancialAccount.objects.create(
        id=account_id,
        type=reg.type,
        institution_id=institution_code,
        custom_institution_id=custom_id,
        nickname=nickname,
        currency=reg.currency,
        ledger_account_id=backing.id,
        last4=last4,
        number_ciphertext=protected.ciphertext if protected else None,
        number_index=protected.index if protected else None,
        key_version=protected.key_version if protected else None,
        open_date=reg.open_date,
        opening_balance_known=known,
        statements_expected=(
            default_statements_expected(reg.type)
            if reg.statements_expected is None
            else reg.statements_expected
        ),
        notes=reg.notes or "",
        created_by=audit.actor_id,
    )
    if reg.type == FinancialAccount.Type.CREDIT_CARD:
        assert reg.credit_limit is not None
        CreditCardDetails.objects.create(
            account=account, credit_limit=reg.credit_limit.amount, network=reg.card_network or None
        )
    holdings.add_version(actor, audit, account, reg.open_date, reg.holders, None)
    if to_post is not None:
        opening.set_opening_balance(
            backing.id, reg.opening_balance_date or reg.open_date, to_post, actor, ctx
        )
    record_audit(
        audit,
        "create",
        "financial_account",
        account.id,
        after={
            "type": reg.type,
            "nickname": nickname,
            "institution": institution_code or (str(custom_id) if custom_id else None),
            "last4": last4,
            "number_set": protected is not None,
            "opening_balance_known": known,
            "currency": reg.currency,
        },
    )
    events.publish(
        account_events.AccountRegistered(
            current_tenant().id,
            account.id,
            reg.type,
            reg.open_date,
            reg.credit_limit.amount if reg.credit_limit is not None else None,
            reg.currency,
        )
    )
    warnings = [{"code": "possible_duplicate", "account_id": str(d.id)} for d in duplicates]
    return Registered(account, warnings)

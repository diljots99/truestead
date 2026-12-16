"""What the loans module (F05) may read from accounts: a loan's backing financial account, its
holders and its institution. Loans never import accounts internals (Principle VII)."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from pfm.accounts.application import accounts, holdings
from pfm.accounts.application import numbers as account_numbers
from pfm.accounts.infrastructure import repositories
from pfm.accounts.infrastructure.models import FinancialAccount
from pfm.audit.application.services import AuditActor
from pfm.common.problems import NotVisible
from pfm.common.shares import Share
from pfm.identity.application.membership import Actor
from pfm.ledger.application import accounts_port

TYPE_LOAN = FinancialAccount.Type.LOAN.value
TYPE_RECEIVABLE = FinancialAccount.Type.LOAN_RECEIVABLE.value
LOAN_TYPES = (FinancialAccount.Type.LOAN, FinancialAccount.Type.LOAN_RECEIVABLE)


@dataclass(frozen=True)
class Holder:
    person_id: uuid.UUID
    legal_pct: Decimal
    responsibility_pct: Decimal


@dataclass(frozen=True)
class LoanAccount:
    id: uuid.UUID
    type: str
    nickname: str
    last4: str | None
    currency: str
    state: str
    ledger_account_id: uuid.UUID
    open_date: dt.date
    close_date: dt.date | None
    opening_balance_known: bool
    institution_code: str | None
    has_full_number: bool


def _dto(account: FinancialAccount) -> LoanAccount:
    return LoanAccount(
        id=account.id,
        type=account.type,
        nickname=account.nickname,
        last4=account.last4,
        currency=account.currency,
        state=account.state,
        ledger_account_id=account.ledger_account_id,
        open_date=account.open_date,
        close_date=account.close_date,
        opening_balance_known=account.opening_balance_known,
        institution_code=account.institution_id,
        has_full_number=account.number_ciphertext is not None,
    )


def get_loan_account(actor: Actor, account_id: uuid.UUID) -> LoanAccount:
    """A loan account this person may see."""
    account = accounts.get_account(actor, account_id)
    if account.type not in LOAN_TYPES:
        raise NotVisible("No such loan.")
    return _dto(account)


def system_loan_account(account_id: uuid.UUID) -> LoanAccount | None:
    """A loan account by id for the system (events, nightly jobs), whoever is asking."""
    account = repositories.account_by_id(account_id)
    if account is None or account.type not in LOAN_TYPES:
        return None
    return _dto(account)


def every_loan_account() -> list[LoanAccount]:
    """Every loan taken or given, closed ones too."""
    rows = repositories.accounts().filter(type__in=[t.value for t in LOAN_TYPES])
    return [_dto(a) for a in rows.order_by("nickname", "id")]


def shares_over(
    account_ids: Sequence[uuid.UUID], days: Sequence[dt.date]
) -> dict[tuple[uuid.UUID, dt.date], tuple[Share, ...]]:
    return holdings.shares_over(account_ids, days)


def visible_ids(actor: Actor) -> set[uuid.UUID]:
    return set(accounts.list_visible_account_ids(actor))


def holders(account_id: uuid.UUID, day: dt.date) -> list[Holder]:
    return [
        Holder(s.person_id, s.legal_pct, s.responsibility_pct)
        for s in holdings.shares_for(account_id, day)
    ]


def person_name(person_id: uuid.UUID) -> str:
    return holdings.person_names().get(person_id, "")


def reveal_number(
    actor: Actor, audit: AuditActor, account_id: uuid.UUID
) -> tuple[str, dt.datetime]:
    """The full loan number to the owner or a legal holder; audited and rate limited by F02."""
    account = accounts.get_account(actor, account_id)
    if account.type not in LOAN_TYPES:
        raise NotVisible("No such loan.")
    return account_numbers.reveal(actor, audit, account)


def ledger_account_of(account_id: uuid.UUID) -> uuid.UUID | None:
    """The ledger account behind any financial account (for example the account an EMI leaves)."""
    account = repositories.account_by_id(account_id)
    return account.ledger_account_id if account is not None else None


def close_loan_account(actor: Actor, audit: AuditActor, account_id: uuid.UUID, on: dt.date) -> None:
    account = repositories.account_by_id(account_id)
    if account is None or account.type not in LOAN_TYPES:
        raise NotVisible("No such loan.")
    accounts.close_account(actor, audit, account, on)


def reopen_loan_account(account_id: uuid.UUID) -> None:
    account = repositories.account_by_id(account_id)
    if account is None or account.type not in LOAN_TYPES:
        raise NotVisible("No such loan.")
    account.state = FinancialAccount.State.ACTIVE
    account.close_date = None
    account.save()
    accounts_port.reopen_account(account.ledger_account_id)

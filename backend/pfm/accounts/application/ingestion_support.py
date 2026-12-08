"""What statement ingestion (F03) may ask of accounts (research R8, R11, R13).

Account lookup never reveals a number: matching uses the keyed blind index or the institution
plus the last four digits. Statements read from a document are stored with `source = import`.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.accounts.application import clearing, statements
from pfm.accounts.domain.numbers import InvalidAccountNumber, normalise_number
from pfm.accounts.infrastructure import crypto
from pfm.accounts.infrastructure.models import FinancialAccount, Statement
from pfm.audit.application.services import AuditActor
from pfm.common.money import Money
from pfm.common.problems import NotVisible
from pfm.identity.application.membership import Actor
from pfm.ledger.application import ingestion_port

CARD_TYPES = ("credit_card",)


@dataclass(frozen=True)
class AccountInfo:
    id: uuid.UUID
    nickname: str
    type: str
    currency: str
    last4: str | None
    institution_code: str | None
    ledger_account_id: uuid.UUID
    is_card: bool
    statements_expected: bool = True


def info(account: FinancialAccount) -> AccountInfo:
    return AccountInfo(
        account.id,
        account.nickname,
        account.type,
        account.currency,
        account.last4,
        account.institution_id,
        account.ledger_account_id,
        account.type in CARD_TYPES,
        account.statements_expected,
    )


def get(account_id: uuid.UUID) -> AccountInfo:
    account = FinancialAccount.objects.filter(id=account_id).first()
    if account is None:
        raise NotVisible("No such account.")
    return info(account)


def blind_index_of(number: str) -> str | None:
    """The keyed blind index of a number read from a statement (the number is not kept)."""
    try:
        normal = normalise_number(number)
    except InvalidAccountNumber:
        return None
    return crypto.blind_index(crypto.load_keyring(), normal)


def find_accounts(
    *,
    number_index: str | None,
    institution_code: str | None,
    last4: str | None,
    is_card: bool,
) -> list[AccountInfo]:
    """Accounts that match the statement: by blind index if given, else institution plus last4."""
    open_accounts = FinancialAccount.objects.exclude(state="closed")
    if number_index:
        found = list(open_accounts.filter(number_index=number_index))
        if found:
            return [info(a) for a in found]
    if not (institution_code and last4):
        return []
    types = list(CARD_TYPES) if is_card else None
    query = open_accounts.filter(institution_id=institution_code, last4=last4)
    query = query.filter(type__in=types) if types else query.exclude(type__in=CARD_TYPES)
    return [info(a) for a in query]


def prefill_for_new_account(
    *, institution_code: str | None, last4: str | None, is_card: bool
) -> dict[str, Any]:
    """Values for the account creation form from what the statement said (FR-003)."""
    return {
        "type": "credit_card" if is_card else "savings",
        "institution_code": institution_code,
        "last4": last4,
    }


def live_statement_periods(account_id: uuid.UUID) -> list[tuple[dt.date, dt.date]]:
    return [
        (s.period_start, s.period_end)
        for s in Statement.objects.filter(account_id=account_id).exclude(state="superseded")
    ]


def previous_closing(account_id: uuid.UUID, before: dt.date) -> Decimal | None:
    row = (
        Statement.objects.filter(account_id=account_id, period_end__lt=before)
        .exclude(state="superseded")
        .order_by("-period_end")
        .first()
    )
    return row.closing_balance if row else None


def create_import_statement(
    actor: Actor,
    audit: AuditActor,
    account_id: uuid.UUID,
    start: dt.date,
    end: dt.date,
    opening: Decimal,
    closing: Decimal,
    document_id: uuid.UUID,
) -> Statement:
    """The F02 statement for the (trimmed) period, marked as read from a document."""
    account = FinancialAccount.objects.get(id=account_id)
    statement = statements.create(
        actor,
        audit,
        statements.StatementInput(
            account_id=account_id,
            period_start=start,
            period_end=end,
            opening_balance=Money(opening, account.currency),
            closing_balance=Money(closing, account.currency),
            document_id=document_id,
        ),
    )
    Statement.objects.filter(id=statement.id).update(source=Statement.Source.IMPORT)
    statement.source = Statement.Source.IMPORT
    return statement


def mark_cleared(
    actor: Actor, audit: AuditActor, statement: Statement, entry_ids: Iterable[uuid.UUID]
) -> int:
    """Mark the account's line of each entry as cleared on this statement (bulk)."""
    account = FinancialAccount.objects.get(id=statement.account_id)
    line_ids = ingestion_port.line_ids_on_account(entry_ids, account.ledger_account_id)
    if not line_ids:
        return 0
    items = [clearing.MarkItem(i, "cleared") for i in line_ids]
    size = clearing.MAX_ITEMS  # a long statement goes in chunks the bulk limit accepts
    with transaction.atomic():
        return sum(
            clearing.apply(actor, audit, statement, account, items[start : start + size])
            for start in range(0, len(items), size)
        )


def retire_import_statement(audit: AuditActor, statement_id: uuid.UUID, reason: str) -> None:
    """Supersede the F02 statement of an import that was undone, so a re-import can replace it."""
    from pfm.accounts.domain import reconciliation as rules

    statement = Statement.objects.get(id=statement_id)
    if statement.state == rules.SUPERSEDED:
        return
    statement.state = rules.next_state("supersede", statement.state)
    statement.save(update_fields=["state"])
    statements.add_event(statement, "superseded", audit, reason=reason)


def create_from_statement(
    actor: Actor,
    audit: AuditActor,
    *,
    name: str,
    type_: str,
    institution_code: str | None,
    last4: str | None,
    open_date: dt.date,
    opening_balance: Decimal | None,
) -> AccountInfo:
    """Add a bank account from what a statement said (FR-003). The number is never accepted here:
    only the last four digits are known. Cards need a credit limit, so they are added from
    Accounts first."""
    from decimal import Decimal as _D  # noqa: F401

    from pfm.accounts.application import registration
    from pfm.common.problems import Problem
    from pfm.ledger.application.posting import PostingContext

    if type_ == "credit_card":
        raise Problem("Add the card from Accounts first, with its credit limit, then choose it.")
    holder = (actor.person_id, Decimal(100), None)
    result = registration.register(
        actor,
        audit,
        registration.Registration(
            type=type_,
            nickname=name.strip(),
            currency="INR",
            open_date=open_date,
            holders=[holder],
            institution_code=institution_code,
            last4=last4,
            opening_balance=Money(opening_balance, "INR") if opening_balance is not None else None,
            opening_balance_date=open_date,
        ),
        PostingContext(actor=audit),
    )
    return info(result.account)


def open_accounts() -> list[AccountInfo]:
    return [info(a) for a in FinancialAccount.objects.exclude(state="closed").order_by("nickname")]

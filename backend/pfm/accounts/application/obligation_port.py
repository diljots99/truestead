"""The accounts module's public port for obligations (F08): paying accounts and balances."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal

from pfm.accounts.application import accounts as account_service
from pfm.accounts.infrastructure import repositories
from pfm.identity.application.membership import Actor
from pfm.ledger.application import accounts_port, obligation_port


@dataclass(frozen=True)
class BalanceInfo:
    balance: Decimal | None
    as_of: dt.date | None


def ledger_account_id(account_id: uuid.UUID) -> uuid.UUID | None:
    row = (
        repositories.accounts()
        .filter(id=account_id)
        .values_list("ledger_account_id", flat=True)
        .first()
    )
    return row


def label(account_id: uuid.UUID) -> str | None:
    row = repositories.accounts().filter(id=account_id).first()
    return row.nickname if row else None


def exists(account_id: uuid.UUID) -> bool:
    return repositories.accounts().filter(id=account_id).exists()


def visible_ids(actor: Actor) -> set[uuid.UUID]:
    """Financial accounts the caller may see."""
    return set(account_service.list_visible_account_ids(actor))


def balance_as_of(account_id: uuid.UUID, day: dt.date) -> BalanceInfo:
    """Latest ledger balance (OQ-4) with the date of the newest posted line; unknown if there is
    no such account or its opening balance was never entered."""
    row = repositories.accounts().filter(id=account_id).first()
    if row is None or not row.opening_balance_known:
        return BalanceInfo(None, None)
    money = accounts_port.balances([row.ledger_account_id], day)[row.ledger_account_id]
    last = obligation_port.last_activity(row.ledger_account_id)
    return BalanceInfo(money.amount, last or row.open_date)


def is_cash_account(ledger_id: uuid.UUID) -> bool:
    """True if the ledger account is a cash wallet (hand-recorded payments, FR-006)."""
    return repositories.accounts().filter(ledger_account_id=ledger_id, type="cash_wallet").exists()

"""Events the accounts module publishes (F19 amendment, research R2). Subscribers register in
their own composition roots."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class AccountRegistered:
    tenant_id: uuid.UUID
    account_id: uuid.UUID
    type: str
    open_date: dt.date
    limit: Decimal | None
    currency: str


@dataclass(frozen=True)
class CardLimitEdited:
    """The owner changed a card's limit through the account screen."""

    tenant_id: uuid.UUID
    account_id: uuid.UUID
    limit: Decimal


@dataclass(frozen=True)
class TransferLinked:
    tenant_id: uuid.UUID
    account_ids: tuple[uuid.UUID, ...]
    entry_ids: tuple[uuid.UUID, ...]


@dataclass(frozen=True)
class TransferUnlinked:
    tenant_id: uuid.UUID
    account_ids: tuple[uuid.UUID, ...]
    entry_ids: tuple[uuid.UUID, ...]

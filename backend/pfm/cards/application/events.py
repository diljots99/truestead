"""Events the cards module publishes (module-ports.md). F10 subscribes."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class CardBillRecorded:
    tenant_id: uuid.UUID
    account_id: uuid.UUID
    statement_id: uuid.UUID
    due_date: dt.date | None
    total_due: Decimal
    minimum_due: Decimal | None


@dataclass(frozen=True)
class CardBillStatusChanged:
    tenant_id: uuid.UUID
    account_id: uuid.UUID
    statement_id: uuid.UUID
    old: str
    new: str

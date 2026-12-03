"""Domain events the ledger publishes (research R2). Other modules subscribe in their apps.py."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class EntriesPosted:
    """An entry was posted (this includes reversals). Published inside the posting transaction.

    `lines` is one (ledger account id, entry date) pair per journal line, so a subscriber can tell
    which accounts and which dates the posting touched without reading the ledger.
    """

    tenant_id: uuid.UUID
    entry_id: uuid.UUID
    kind: str
    entry_date: dt.date
    lines: tuple[tuple[uuid.UUID, dt.date], ...]


@dataclass(frozen=True)
class CategoryTagged:
    """A line was given a category tag version. Published inside the tagging transaction (F05)."""

    tenant_id: uuid.UUID
    entry_id: uuid.UUID
    line_id: uuid.UUID
    old_category_id: uuid.UUID | None
    new_category_id: uuid.UUID
    source: str
    recorded_by: str

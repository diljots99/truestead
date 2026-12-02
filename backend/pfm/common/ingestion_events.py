"""Events the statement ingestion module publishes (F10 notifications subscribe later)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class ImportPosted:
    tenant_id: uuid.UUID
    import_id: uuid.UUID
    account_id: uuid.UUID | None
    lines_posted: int
    auto_posted: bool


@dataclass(frozen=True)
class ImportNeedsReview:
    tenant_id: uuid.UUID
    import_id: uuid.UUID
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class ImportFailed:
    tenant_id: uuid.UUID
    import_id: uuid.UUID
    error: str


@dataclass(frozen=True)
class MailboxNeedsReconnect:
    tenant_id: uuid.UUID
    mailbox_id: uuid.UUID
    address: str


@dataclass(frozen=True)
class AlertDiscrepancyRaised:
    tenant_id: uuid.UUID
    import_id: uuid.UUID
    entry_id: uuid.UUID

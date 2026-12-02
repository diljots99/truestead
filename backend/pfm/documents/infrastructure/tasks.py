"""Scheduled and background jobs for the vault (research R10)."""

from __future__ import annotations

import uuid

from celery import shared_task

from pfm.common.tenancy import tenant_context
from pfm.documents.application import bin as vault_bin
from pfm.documents.application import durability, extraction
from pfm.documents.infrastructure import backup


@shared_task(name="documents.fixity_check")  # type: ignore[untyped-decorator]
def fixity_check() -> int:
    """Daily: re-hash the longest-unchecked documents so each is checked at least monthly."""
    results = durability.for_every_household(durability.fixity_check)
    return sum(r.checked for r in results.values())


@shared_task(name="documents.orphan_sweep")  # type: ignore[untyped-decorator]
def orphan_sweep() -> int:
    """Daily: delete stored objects no document refers to, and report documents with no object."""
    results = durability.for_every_household(durability.orphan_sweep)
    return sum(len(r.deleted) for r in results.values())


@shared_task(name="documents.extract_text")  # type: ignore[untyped-decorator]
def extract_text(tenant_id: str, document_id: str) -> str:
    """Read one document's text, build suggestions and the search vector."""
    with tenant_context(uuid.UUID(tenant_id)):
        return str(extraction.extract(uuid.UUID(document_id)).status)


@shared_task(name="documents.reindex")  # type: ignore[untyped-decorator]
def reindex() -> int:
    """Daily: rebuild search vectors whose tokeniser version is out of date."""
    return sum(durability.for_every_household(extraction.reindex_stale).values())


@shared_task(name="documents.purge_due")  # type: ignore[untyped-decorator]
def purge_due() -> int:
    """Daily: permanently remove documents that have been in the bin for 30 days."""
    return sum(durability.for_every_household(vault_bin.purge_due).values())


@shared_task(name="documents.backup_run")  # type: ignore[untyped-decorator]
def backup_run() -> str:
    """Daily: encrypted off-site backup of the database and storage objects."""
    return str(backup.run_backup().status)

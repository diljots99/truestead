"""Scheduled and background jobs for the vault (research R10)."""

from __future__ import annotations

from celery import shared_task

from pfm.documents.application import durability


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

"""Scheduled jobs (research R11)."""

from __future__ import annotations

from celery import shared_task

from pfm.ledger.application import recurring


@shared_task(name="ledger.generate_expected_entries")  # type: ignore[untyped-decorator]
def generate_expected_entries() -> int:
    """Daily: keep every recurring item's expected entries generated 12 months ahead."""
    return recurring.materialise_all_households()

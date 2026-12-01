"""Scheduled jobs for the accounts module."""

from __future__ import annotations

from celery import shared_task

from pfm.accounts.application import break_detection


@shared_task(name="accounts.verify_reconciled_statements")  # type: ignore[untyped-decorator]
def verify_reconciled_statements() -> int:
    """Nightly: flag any reconciled statement whose ledger balance has drifted."""
    return break_detection.verify_all_households()

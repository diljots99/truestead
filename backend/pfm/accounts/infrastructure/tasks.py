"""Scheduled jobs for the accounts module."""

from __future__ import annotations

from celery import shared_task

from pfm.accounts.application import break_detection


@shared_task(name="accounts.verify_reconciled_statements")  # type: ignore[untyped-decorator]
def verify_reconciled_statements() -> int:
    """Nightly: flag any reconciled statement whose ledger balance has drifted."""
    return break_detection.verify_all_households()


@shared_task(name="accounts.run_transfer_matching")  # type: ignore[untyped-decorator]
def run_transfer_matching(tenant_id: str) -> int:
    """Find and propose transfers among one household's accounts (idempotent)."""
    import uuid

    from pfm.accounts.application import transfers
    from pfm.common.tenancy import tenant_context

    with tenant_context(uuid.UUID(tenant_id)):
        result = transfers.run_matching()
    return result.proposed + result.auto_linked


@shared_task(name="accounts.sweep_transfer_matching")  # type: ignore[untyped-decorator]
def sweep_transfer_matching() -> int:
    """Nightly: run matching for every household, in case an event was missed."""
    from pfm.identity.application.membership import all_tenant_ids

    return sum(run_transfer_matching(str(tenant_id)) for tenant_id in all_tenant_ids())

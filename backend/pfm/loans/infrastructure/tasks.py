"""Scheduled jobs for the loans module: nightly re-verification, gold alerts, reminders."""

from __future__ import annotations

import uuid

from celery import shared_task


@shared_task(name="loans.nightly_for")  # type: ignore[untyped-decorator]
def nightly_for(tenant_id: str) -> int:
    from pfm.common.tenancy import tenant_context
    from pfm.loans.application import alerts, reminders, soa

    with tenant_context(uuid.UUID(tenant_id)):
        return soa.nightly_reverify() + alerts.evaluate_all() + reminders.publish_due()


@shared_task(name="loans.nightly")  # type: ignore[untyped-decorator]
def nightly() -> int:
    """Every household: re-check reconciled statements, gold-loan ratios and reminders."""
    from pfm.identity.application.membership import all_tenant_ids

    return sum(nightly_for(str(t)) for t in all_tenant_ids())

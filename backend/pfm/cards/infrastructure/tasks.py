"""Scheduled jobs for the cards module."""

from __future__ import annotations

import uuid

from celery import shared_task


@shared_task(name="cards.refresh_bill_statuses_for")  # type: ignore[untyped-decorator]
def refresh_bill_statuses_for(tenant_id: str) -> int:
    from pfm.cards.application import nightly
    from pfm.common.tenancy import tenant_context

    with tenant_context(uuid.UUID(tenant_id)):
        return nightly.refresh_statuses()


@shared_task(name="cards.refresh_bill_statuses")  # type: ignore[untyped-decorator]
def refresh_bill_statuses() -> int:
    """Nightly, for every household."""
    from pfm.identity.application.membership import all_tenant_ids

    return sum(refresh_bill_statuses_for(str(t)) for t in all_tenant_ids())

"""Celery tasks: nightly property work per household."""

from __future__ import annotations

import uuid

from celery import shared_task


@shared_task(name="properties.nightly_for")  # type: ignore[untyped-decorator]
def nightly_for(tenant_id: str) -> int:
    from pfm.common.clock import household_today
    from pfm.common.tenancy import tenant_context
    from pfm.identity.application.membership import current_tenant
    from pfm.properties.application import nightly

    with tenant_context(uuid.UUID(tenant_id)):
        today = household_today(current_tenant().time_zone)
        result = nightly.run(today)
        return result.rows_added + result.started + result.grants_expired


@shared_task(name="properties.nightly")  # type: ignore[untyped-decorator]
def nightly_all() -> int:
    from pfm.identity.application.membership import all_tenant_ids

    return sum(nightly_for(str(t)) for t in all_tenant_ids())

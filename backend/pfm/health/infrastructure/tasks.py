"""Month-end job (T058, Q8): household and each member on the responsibility basis."""

from __future__ import annotations

import uuid

from celery import shared_task


@shared_task(name="health.month_end_snapshots_for")  # type: ignore[untyped-decorator]
def month_end_snapshots_for(tenant_id: str) -> int:
    from pfm.common.clock import household_today
    from pfm.common.tenancy import tenant_context
    from pfm.health.application import month_end
    from pfm.identity.application.membership import current_tenant

    with tenant_context(uuid.UUID(tenant_id)):
        today = household_today(current_tenant().time_zone)
        return month_end.snapshot_last_month_end(today)


@shared_task(name="health.month_end_snapshots")  # type: ignore[untyped-decorator]
def month_end_snapshots() -> int:
    from pfm.identity.application.membership import all_tenant_ids

    return sum(month_end_snapshots_for(str(t)) for t in all_tenant_ids())

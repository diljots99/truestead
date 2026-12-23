"""Celery tasks for notifications: the five-minute dispatch tick and the retention purge."""

from __future__ import annotations

import datetime as dt

from celery import shared_task

from pfm.common.clock import get_clock
from pfm.common.tenancy import tenant_context
from pfm.identity.application.membership import all_tenant_ids

RETENTION = dt.timedelta(days=730)  # 24 months (OQ-9)


def dispatch_all(now: dt.datetime | None = None) -> int:
    from pfm.notifications.application import dispatch

    at = now or get_clock().now()
    total = 0
    for tenant in all_tenant_ids():
        with tenant_context(tenant):
            total += int(dispatch.dispatch_due(at)["sent"])
    return total


def purge_old(now: dt.datetime | None = None) -> int:
    from pfm.notifications.application import retention

    at = now or get_clock().now()
    total = 0
    for tenant in all_tenant_ids():
        with tenant_context(tenant):
            total += retention.purge_before(at - RETENTION)
    return total


@shared_task(name="notifications.dispatch_tick")  # type: ignore[untyped-decorator]
def dispatch_tick() -> int:
    return dispatch_all()


@shared_task(name="notifications.purge_old")  # type: ignore[untyped-decorator]
def purge_old_task() -> int:
    return purge_old()

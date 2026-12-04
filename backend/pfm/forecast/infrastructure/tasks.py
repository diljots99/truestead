"""Celery tasks: debounced refresh, nightly run, Monday checkpoint, measurement, retention.

Each runs per household inside its own tenant context (T020, T021, T116).
"""

from __future__ import annotations

import datetime as dt
import uuid

from celery import shared_task

DEBOUNCE_SECONDS = 15
RETENTION_SUPERSEDED_DAYS = 7
RETENTION_CHECKPOINT_DAYS = 13 * 31


def debounce_key(tenant_id: uuid.UUID | str) -> str:
    return f"forecast:dirty:{tenant_id}"


@shared_task(name="forecast.refresh")  # type: ignore[untyped-decorator]
def refresh_forecast(tenant_id: str, trigger: str = "event") -> str:
    from django.core.cache import cache

    from pfm.common.tenancy import tenant_context
    from pfm.forecast.application import runs

    cache.delete(debounce_key(tenant_id))
    with tenant_context(uuid.UUID(tenant_id)):
        return str(runs.compute(trigger).role)


@shared_task(name="forecast.nightly")  # type: ignore[untyped-decorator]
def nightly() -> int:
    from pfm.identity.application.membership import all_tenant_ids

    tenants = all_tenant_ids()
    for tenant in tenants:
        refresh_forecast(str(tenant), "nightly")
    return len(tenants)


@shared_task(name="forecast.checkpoint")  # type: ignore[untyped-decorator]
def checkpoint_weekly() -> int:
    from pfm.common.tenancy import tenant_context
    from pfm.forecast.application import accuracy
    from pfm.identity.application.membership import all_tenant_ids

    made = 0
    for tenant in all_tenant_ids():
        with tenant_context(tenant):
            made += accuracy.make_checkpoint() is not None
    return made


@shared_task(name="forecast.measure")  # type: ignore[untyped-decorator]
def measure_due() -> int:
    from pfm.common.tenancy import tenant_context
    from pfm.forecast.application import accuracy
    from pfm.identity.application.membership import all_tenant_ids

    total = 0
    for tenant in all_tenant_ids():
        with tenant_context(tenant):
            total += accuracy.measure_due()
    return total


def retain(today: dt.date | None = None) -> tuple[int, int]:
    """Delete old superseded runs; drop old checkpoint snapshots but keep accuracy records (R13)."""
    from pfm.common.clock import get_clock
    from pfm.forecast.infrastructure import models

    now = get_clock().now()
    old = now - dt.timedelta(days=RETENTION_SUPERSEDED_DAYS)
    deleted, _ = models.ForecastRun.objects.filter(role="superseded", computed_at__lt=old).delete()
    cutoff = now - dt.timedelta(days=RETENTION_CHECKPOINT_DAYS)
    dropped = models.ForecastRun.objects.filter(
        role="checkpoint", computed_at__lt=cutoff, snapshot__isnull=False
    ).update(snapshot=None)
    return deleted, dropped


@shared_task(name="forecast.retention")  # type: ignore[untyped-decorator]
def retention() -> int:
    from pfm.common.tenancy import tenant_context
    from pfm.identity.application.membership import all_tenant_ids

    total = 0
    for tenant in all_tenant_ids():
        with tenant_context(tenant):
            deleted, dropped = retain()
            total += deleted + dropped
    return total

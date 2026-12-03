"""Nightly detection tasks (research R18, R19)."""

from __future__ import annotations

import uuid

from celery import shared_task

from pfm.common.tenancy import tenant_context
from pfm.identity.application.membership import all_tenant_ids
from pfm.insights.application import recurring, spending_alerts


@shared_task(name="insights.detect_recurring")  # type: ignore[untyped-decorator]
def detect_recurring(tenant_id: str | None = None) -> int:
    tenants = [uuid.UUID(tenant_id)] if tenant_id else all_tenant_ids()
    total = 0
    for tenant in tenants:
        with tenant_context(tenant):
            total += len(recurring.run_detection())
    return total


@shared_task(name="insights.evaluate_spending_alerts")  # type: ignore[untyped-decorator]
def evaluate_spending_alerts(tenant_id: str | None = None) -> int:
    tenants = [uuid.UUID(tenant_id)] if tenant_id else all_tenant_ids()
    total = 0
    for tenant in tenants:
        with tenant_context(tenant):
            total += len(spending_alerts.evaluate())
    return total

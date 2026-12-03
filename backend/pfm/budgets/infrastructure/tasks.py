"""Budget alert evaluation: debounced per household (research R16)."""

from __future__ import annotations

import uuid

from celery import shared_task

from pfm.budgets.application import alerts
from pfm.common.tenancy import tenant_context
from pfm.identity.application.membership import all_tenant_ids


@shared_task(name="budgets.evaluate_budget_alerts")  # type: ignore[untyped-decorator]
def evaluate_budget_alerts(tenant_id: str) -> int:
    with tenant_context(uuid.UUID(tenant_id)):
        return len(alerts.evaluate())


@shared_task(name="budgets.nightly_alert_pass")  # type: ignore[untyped-decorator]
def nightly_alert_pass() -> int:
    total = 0
    for tenant in all_tenant_ids():
        with tenant_context(tenant):
            total += len(alerts.evaluate())
    return total

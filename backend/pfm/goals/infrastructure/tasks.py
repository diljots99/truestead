"""Celery tasks: achievement evaluation, nightly sweep, month-start emergency-fund snapshot."""

from __future__ import annotations

import uuid

from celery import shared_task


@shared_task(name="goals.evaluate_goal")  # type: ignore[untyped-decorator]
def evaluate_goal(tenant_id: str, goal_id: str) -> bool:
    from pfm.common.tenancy import tenant_context
    from pfm.goals.application.services import completion

    with tenant_context(uuid.UUID(tenant_id)):
        return completion.evaluate_goal(uuid.UUID(goal_id))


@shared_task(name="goals.sweep_for")  # type: ignore[untyped-decorator]
def sweep_for(tenant_id: str) -> int:
    from pfm.common.tenancy import tenant_context
    from pfm.goals.application.services import completion

    with tenant_context(uuid.UUID(tenant_id)):
        return completion.evaluate_all()


@shared_task(name="goals.nightly_sweep")  # type: ignore[untyped-decorator]
def nightly_sweep() -> int:
    from pfm.identity.application.membership import all_tenant_ids

    return sum(sweep_for(str(t)) for t in all_tenant_ids())


@shared_task(name="goals.snapshot_for")  # type: ignore[untyped-decorator]
def snapshot_for(tenant_id: str) -> int:
    from pfm.common.clock import household_today
    from pfm.common.tenancy import tenant_context
    from pfm.goals.application.services import emergency_fund
    from pfm.identity.application.membership import current_tenant

    with tenant_context(uuid.UUID(tenant_id)):
        today = household_today(current_tenant().time_zone)
        return emergency_fund.snapshot_all(today)


@shared_task(name="goals.snapshot_emergency_funds")  # type: ignore[untyped-decorator]
def snapshot_emergency_funds() -> int:
    """Runs daily; each household snapshots only on the first day of its own month."""
    from pfm.identity.application.membership import all_tenant_ids

    return sum(snapshot_for(str(t)) for t in all_tenant_ids())

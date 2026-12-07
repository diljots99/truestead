"""Celery tasks: the daily lapse and renewal evaluation, and the nightly payment re-check."""

from __future__ import annotations

import logging

from celery import shared_task

log = logging.getLogger(__name__)


@shared_task(name="insurance.evaluate")  # type: ignore[untyped-decorator]
def evaluate_insurance() -> int:
    """Raise due alerts for every household. Idempotent: the dedupe key stops a second send."""
    from pfm.common.tenancy import tenant_context
    from pfm.identity.application.membership import all_tenant_ids
    from pfm.insurance.application import evaluation

    total = 0
    for tenant_id in all_tenant_ids():
        with tenant_context(tenant_id):
            total += evaluation.evaluate()
    return total


@shared_task(name="insurance.verify_payments")  # type: ignore[untyped-decorator]
def verify_payments() -> int:
    """Re-check that every matched premium still points at a posted entry. Returns the problems."""
    from pfm.common.tenancy import tenant_context
    from pfm.identity.application.membership import all_tenant_ids
    from pfm.insurance.application import evaluation

    total = 0
    for tenant_id in all_tenant_ids():
        with tenant_context(tenant_id):
            total += len(evaluation.verify_payments())
    return total

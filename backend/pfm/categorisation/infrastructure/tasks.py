"""Celery tasks for categorisation (research R2)."""

from __future__ import annotations

import datetime as dt
import uuid

from celery import shared_task

from pfm.categorisation.application import ai, outbox
from pfm.categorisation.infrastructure.models import CategorisationAttempt
from pfm.common.clock import get_clock
from pfm.common.tenancy import tenant_context
from pfm.identity.application.membership import all_tenant_ids


@shared_task(name="categorisation.categorise_entries")  # type: ignore[untyped-decorator]
def categorise_entries(tenant_id: str) -> int:
    with tenant_context(uuid.UUID(tenant_id)):
        return outbox.process_pending()


@shared_task(name="categorisation.sweep_uncategorised")  # type: ignore[untyped-decorator]
def sweep_uncategorised() -> int:
    total = 0
    for tenant in all_tenant_ids():
        with tenant_context(tenant):
            total += outbox.process_pending(older_than_seconds=60)
    return total


@shared_task(name="categorisation.purge_attempts")  # type: ignore[untyped-decorator]
def purge_categorisation_attempts() -> int:
    cutoff = get_clock().now() - dt.timedelta(days=396)  # 13 months
    total = 0
    for tenant in all_tenant_ids():
        with tenant_context(tenant):
            deleted, _ = CategorisationAttempt.objects.filter(created_at__lt=cutoff).delete()
            total += deleted
    return total


@shared_task(name="categorisation.suggest_with_ai")  # type: ignore[untyped-decorator]
def suggest_with_ai(tenant_id: str) -> int:
    """Ask the owner's AI provider about untagged lines, once per payee (off without a key)."""
    with tenant_context(uuid.UUID(tenant_id)):
        return ai.suggest_for_untagged()

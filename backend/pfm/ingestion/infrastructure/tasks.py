"""Background jobs: read and post an import, re-run a failed one (plan: tasks.py)."""

from __future__ import annotations

import uuid

from celery import shared_task

from pfm.common.tenancy import tenant_context


@shared_task(name="ingestion.process_import")  # type: ignore[untyped-decorator]
def process_import(tenant_id: str, import_id: str) -> str:
    from pfm.ingestion.application import runner

    with tenant_context(uuid.UUID(tenant_id)):
        return str(runner.process(uuid.UUID(import_id)).state)


@shared_task(name="ingestion.collect_mail")  # type: ignore[untyped-decorator]
def collect_mail() -> int:
    """Every 15 minutes: collect from each active mailbox of every household (SC-007, SC-007a)."""
    from pfm.audit.application.services import SYSTEM
    from pfm.identity.application.membership import all_tenant_ids, owner_actor
    from pfm.ingestion.application import collection
    from pfm.ingestion.infrastructure.models import MailboxConnection

    total = 0
    for tenant_id in all_tenant_ids():
        with tenant_context(tenant_id):
            actor = owner_actor()
            for mailbox in MailboxConnection.objects.filter(status__in=["active", "error"]):
                total += len(collection.collect_and_process(mailbox.id, SYSTEM, actor))
    return total

"""Celery task: render one queued export under its household (T061)."""

from __future__ import annotations

import uuid

from celery import shared_task


@shared_task(name="reporting.render_export")  # type: ignore[untyped-decorator]
def render_export(tenant_id: str, export_id: str, user_id: str) -> str:
    from pfm.audit.application.services import AuditActor
    from pfm.common.tenancy import tenant_context
    from pfm.reporting.application import export

    with tenant_context(uuid.UUID(tenant_id)):
        row = export.run(uuid.UUID(export_id), AuditActor("user", user_id, "system", ""))
        return str(row.status)

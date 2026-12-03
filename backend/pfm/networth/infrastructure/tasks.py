"""Nightly job: delete view marks older than 24 months (data-model DashboardViewMark, T090)."""

from __future__ import annotations

import uuid

from celery import shared_task


@shared_task(name="networth.purge_view_marks_for")  # type: ignore[untyped-decorator]
def purge_view_marks_for(tenant_id: str) -> int:
    from pfm.common.tenancy import tenant_context
    from pfm.networth.application import view_marks

    with tenant_context(uuid.UUID(tenant_id)):
        return view_marks.purge_old_marks()


@shared_task(name="networth.purge_view_marks")  # type: ignore[untyped-decorator]
def purge_view_marks() -> int:
    """Every household, in its own tenant context."""
    from pfm.identity.application.membership import all_tenant_ids

    return sum(purge_view_marks_for(str(t)) for t in all_tenant_ids())

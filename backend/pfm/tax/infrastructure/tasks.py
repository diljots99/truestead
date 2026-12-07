"""Celery tasks: pack build and the nightly snapshot reproduction check."""

from __future__ import annotations

import uuid

from celery import shared_task

from pfm.common.tenancy import tenant_context


@shared_task(name="tax.build_pack")  # type: ignore[untyped-decorator]
def build_pack(tenant_id: str, pack_id: str, user_id: int) -> str:
    from pfm.audit.application.services import AuditActor
    from pfm.identity.application.membership import actor_for
    from pfm.tax.application import packs
    from pfm.tax.infrastructure import models as m

    with tenant_context(uuid.UUID(tenant_id)):
        pack = m.Pack.objects.get(id=pack_id)
        actor = actor_for(user_id)
        audit = AuditActor("user", str(user_id), "system")
        return packs.build(actor, audit, pack).status


@shared_task(name="tax.check_snapshots")  # type: ignore[untyped-decorator]
def check_snapshots() -> int:
    """Return how many saved snapshots no longer reproduce (should always be zero)."""
    from pfm.identity.application.membership import all_tenant_ids
    from pfm.tax.application import estimates
    from pfm.tax.infrastructure import models as m

    bad = 0
    for tenant in all_tenant_ids():
        with tenant_context(tenant):
            bad += sum(1 for s in m.Snapshot.objects.all() if not estimates.reproduces(s))
    return bad

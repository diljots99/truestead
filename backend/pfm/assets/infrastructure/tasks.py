"""Scheduled jobs: the nightly suggestion sweep and expiry of unanswered valuation proposals."""

from __future__ import annotations

import uuid

from celery import shared_task


@shared_task(name="assets.nightly_for")  # type: ignore[untyped-decorator]
def nightly_for(tenant_id: str) -> int:
    from pfm.assets.application import suggestions, valuations
    from pfm.common.tenancy import tenant_context

    with tenant_context(uuid.UUID(tenant_id)):
        return suggestions.sweep() + valuations.expire_stale()


@shared_task(name="assets.nightly")  # type: ignore[untyped-decorator]
def nightly() -> int:
    from pfm.identity.application.membership import all_tenant_ids

    return sum(nightly_for(str(t)) for t in all_tenant_ids())

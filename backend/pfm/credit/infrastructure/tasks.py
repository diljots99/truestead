"""Celery tasks: read a report, and recheck a member's reports when platform records change."""

from __future__ import annotations

import logging
import uuid

from celery import shared_task

log = logging.getLogger(__name__)


@shared_task(name="credit.read_report")  # type: ignore[untyped-decorator]
def read_report(tenant_id: str, report_id: str) -> str:
    """Read, check and record one report (the all-or-nothing rule is one transaction)."""
    from pfm.common.tenancy import tenant_context
    from pfm.credit.application import reports

    with tenant_context(uuid.UUID(tenant_id)):
        return reports.process(uuid.UUID(report_id)).state


@shared_task(name="credit.recheck_member")  # type: ignore[untyped-decorator]
def recheck_member(tenant_id: str, member_id: str) -> int:
    """Re-run the cross-check on a member's recorded reports after a platform record changed."""
    from pfm.common.tenancy import tenant_context
    from pfm.credit.application import crosscheck
    from pfm.credit.infrastructure.models import BureauReport

    with tenant_context(uuid.UUID(tenant_id)):
        rows = list(BureauReport.objects.filter(member_id=uuid.UUID(member_id), state="recorded"))
        for report in rows:
            crosscheck.run(report)
        return len(rows)

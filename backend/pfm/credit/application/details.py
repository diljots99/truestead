"""Personal details: sealed on save, masked everywhere, revealed only after re-authentication
(research R13, FR-014). Every reveal is audited without the values."""

from __future__ import annotations

import uuid
from typing import Any

from pfm.audit.application.services import AuditActor, record_audit
from pfm.credit.application import access, errors
from pfm.credit.domain import masking
from pfm.credit.infrastructure import crypto
from pfm.credit.infrastructure.models import BureauReport, ReportPersonalDetail
from pfm.identity.application.membership import Actor


def store(report: BureauReport, details: list[tuple[str, str]]) -> None:
    seen: dict[str, int] = {}
    for kind, value in details:
        position = seen.get(kind, 0)
        seen[kind] = position + 1
        ReportPersonalDetail.objects.create(
            report=report,
            kind=kind,
            value_ct=crypto.seal_detail(kind, value),
            masked=masking.mask_detail(kind, value),
            position=position,
        )


def _report(actor: Actor, report_id: uuid.UUID) -> BureauReport:
    report: BureauReport | None = BureauReport.objects.filter(id=report_id).first()
    if report is None or not access.can_view_member(actor, report.member_id):
        raise errors.NotFound("No such report.")
    return report


def masked(actor: Actor, report_id: uuid.UUID) -> list[dict[str, str]]:
    report = _report(actor, report_id)
    rows = ReportPersonalDetail.objects.filter(report=report).order_by("kind", "position")
    return [{"kind": r.kind, "masked": r.masked} for r in rows]


def reveal(
    actor: Actor, audit: AuditActor, report_id: uuid.UUID, kinds: list[str]
) -> list[dict[str, Any]]:
    report = _report(actor, report_id)
    rows = list(
        ReportPersonalDetail.objects.filter(report=report, kind__in=kinds).order_by(
            "kind", "position"
        )
    )
    out = [{"kind": r.kind, "value": crypto.open_detail(r.kind, bytes(r.value_ct))} for r in rows]
    record_audit(
        audit,
        "credit.personal_details.revealed",
        "credit_report",
        report.id,
        after={"kinds": sorted(set(kinds)), "count": len(out)},
    )
    return out

"""Credit reports and disputes as document link targets (assumption A1).

Visibility is `can_view_member`, so a report's document links are shown only to the member and the
owner, never through the account-holder rules of other modules.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from pfm.credit.application import access
from pfm.credit.infrastructure.models import BureauReport, Dispute
from pfm.documents.application import targets
from pfm.identity.application.membership import Actor


class ReportTarget:
    kind = "credit_report"

    def exists(self, target_id: uuid.UUID) -> bool:
        return BureauReport.objects.filter(id=target_id).exists()

    def labels(self, target_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
        rows = BureauReport.objects.filter(id__in=list(target_ids))
        return {
            r.id: f"{(r.bureau or 'credit').upper()} report"
            + (f" {r.report_date:%d %b %Y}" if r.report_date else "")
            for r in rows
        }

    def visible_to(self, actor: Actor, target_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
        rows = BureauReport.objects.filter(id__in=list(target_ids)).values_list("id", "member_id")
        return {rid for rid, member in rows if access.can_view_member(actor, member)}


class DisputeTarget:
    kind = "credit_dispute"

    def exists(self, target_id: uuid.UUID) -> bool:
        return Dispute.objects.filter(id=target_id).exists()

    def labels(self, target_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
        rows = Dispute.objects.filter(id__in=list(target_ids))
        return {r.id: f"{r.bureau.upper()} dispute {r.raised_on:%d %b %Y}" for r in rows}

    def visible_to(self, actor: Actor, target_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
        rows = Dispute.objects.filter(id__in=list(target_ids)).values_list("id", "member_id")
        return {rid for rid, member in rows if access.can_view_member(actor, member)}


def register_all() -> None:
    for target in (ReportTarget(), DisputeTarget()):
        if target.kind not in targets.kinds():
            targets.register(target)

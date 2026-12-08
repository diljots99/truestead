"""Score history per member and bureau, and factual differences between reports (T085; R10).
Computed on read from stored facts; nothing is combined across bureaus."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from pfm.credit.application import access, errors, reminders, settings
from pfm.credit.domain import reference
from pfm.credit.domain.differences import SnapAccount, Snapshot, diff_reports
from pfm.credit.infrastructure.models import BureauReport
from pfm.identity.application.membership import Actor


def _today() -> dt.date:
    from pfm.credit.application.reports import today

    return today()


def history(
    actor: Actor,
    member_id: uuid.UUID | None = None,
    start: dt.date | None = None,
    end: dt.date | None = None,
) -> list[dict[str, Any]]:
    qs = BureauReport.objects.filter(
        member_id__in=access.visible_member_ids(actor), state="recorded"
    )
    if member_id:
        qs = qs.filter(member_id=member_id)
    if start:
        qs = qs.filter(report_date__gte=start)
    if end:
        qs = qs.filter(report_date__lte=end)
    series: dict[tuple[uuid.UUID, str], list[BureauReport]] = {}
    for r in qs.order_by("report_date", "received_at", "id"):
        series.setdefault((r.member_id, r.bureau or ""), []).append(r)
    out = []
    for (member, bureau), rows in sorted(series.items(), key=lambda kv: (str(kv[0][0]), kv[0][1])):
        latest = rows[-1]
        due = reminders.add_months(latest.report_date, settings.refresh_months(member))  # type: ignore[arg-type]
        lo, hi = latest.score_min, latest.score_max
        if lo is None:
            lo, hi = reference.scale_for(bureau)
        out.append(
            {
                "member_id": member,
                "bureau": bureau,
                "scale_min": lo,
                "scale_max": hi,
                "latest_report_age_days": (_today() - latest.report_date).days,  # type: ignore[operator]
                "refresh_overdue": due < _today(),
                "points": rows,
            }
        )
    return out


def _snapshot(report: BureauReport) -> Snapshot:
    accounts = []
    for a in report.accounts.prefetch_related("months"):
        late = frozenset(
            f"{m.month.year:04d}-{m.month.month:02d}"
            for m in a.months.all()
            if (m.days_past_due or 0) > 0
        )
        accounts.append(
            SnapAccount(
                bytes(a.tradeline_key).hex(),
                a.lender_name,
                a.close_date,
                a.current_balance,
                a.credit_limit,
                a.revolving,
                a.status_class,
                late,
                str(a.id),
            )
        )
    enquiries = list(report.enquiries.all())
    keys = {bytes(e.enquiry_key).hex(): e.lender_name for e in enquiries}
    return Snapshot(report.score, tuple(accounts), frozenset(keys), keys)


def previous_report(report: BureauReport) -> BureauReport | None:
    return (
        BureauReport.objects.filter(
            member_id=report.member_id,
            bureau=report.bureau,
            state="recorded",
            report_date__lt=report.report_date,
        )
        .order_by("-report_date", "-received_at")
        .first()
    )


def differences(actor: Actor, newer_id: uuid.UUID) -> dict[str, Any]:
    newer = BureauReport.objects.filter(id=newer_id, state="recorded").first()
    if newer is None or not access.can_view_member(actor, newer.member_id):
        raise errors.NotFound("No such report.")
    older = previous_report(newer)
    if older is None:
        raise errors.NotFound("There is no earlier report from this bureau to compare with.")
    items = diff_reports(_snapshot(older), _snapshot(newer))
    return {
        "older_report_id": older.id,
        "newer_report_id": newer.id,
        "bureau": newer.bureau,
        "items": items,
    }

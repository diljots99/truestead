"""Disputes (T094, T095; research R17): recorded, never filed. The platform files nothing."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import get_clock
from pfm.credit.application import access, enquiries, errors, flags, reminders
from pfm.credit.domain import disputes as rules
from pfm.credit.infrastructure.models import (
    BureauReport,
    CrossCheckFlag,
    Dispute,
    ReportAccount,
    ReportEnquiry,
)
from pfm.identity.application.membership import Actor


def _today() -> dt.date:
    from pfm.credit.application.reports import today

    return today()


def get(actor: Actor, dispute_id: uuid.UUID) -> Dispute:
    row: Dispute | None = Dispute.objects.filter(id=dispute_id).first()
    if row is None or not access.can_view_member(actor, row.member_id):
        raise errors.NotFound("No such dispute.")
    return row


def list_for(
    actor: Actor, status: str | None = None, member_id: uuid.UUID | None = None
) -> list[Dispute]:
    qs = Dispute.objects.filter(member_id__in=access.visible_member_ids(actor))
    if status:
        qs = qs.filter(status=status)
    if member_id:
        qs = qs.filter(member_id=member_id)
    return list(qs.order_by("-raised_on", "id"))


def _subject_member(actor: Actor, body: dict[str, Any]) -> uuid.UUID:
    if not rules.subjects_valid(
        body.get("flag_id"), body.get("enquiry_id"), body.get("report_account_id")
    ):
        raise errors.Invalid("A dispute is about exactly one flag, enquiry or account.")
    if body.get("flag_id"):
        return flags.get(actor, body["flag_id"]).member_id
    if body.get("enquiry_id"):
        return enquiries.get(actor, body["enquiry_id"]).report.member_id
    acct = (
        ReportAccount.objects.select_related("report").filter(id=body["report_account_id"]).first()
    )
    if acct is None or not access.can_view_member(actor, acct.report.member_id):
        raise errors.NotFound("No such account.")
    member: uuid.UUID = acct.report.member_id
    return member


@transaction.atomic
def create(actor: Actor, audit: AuditActor, body: dict[str, Any]) -> Dispute:
    member = _subject_member(actor, body)
    row: Dispute = Dispute.objects.create(
        member_id=member,
        flag_id=body.get("flag_id"),
        enquiry_id=body.get("enquiry_id"),
        report_account_id=body.get("report_account_id"),
        bureau=body["bureau"],
        raised_on=body["raised_on"],
        reference=body.get("reference"),
        notes=body.get("notes"),
        last_reviewed_on=body["raised_on"],
        created_by=audit.actor_id,
    )
    if row.flag_id:
        CrossCheckFlag.objects.filter(id=row.flag_id).update(
            state="disputed", state_changed_at=get_clock().now()
        )
    record_audit(
        audit,
        "credit.dispute.created",
        "credit_dispute",
        row.id,
        after={"bureau": row.bureau, "raised_on": row.raised_on.isoformat()},
    )
    reminders.reschedule(member)
    return row


@transaction.atomic
def update(
    actor: Actor, audit: AuditActor, dispute_id: uuid.UUID, changes: dict[str, Any]
) -> Dispute:
    row = get(actor, dispute_id)
    before = {"status": row.status, "reference": row.reference}
    for field in ("reference", "notes"):
        if field in changes:
            setattr(row, field, changes[field])
    if changes.get("mark_reviewed"):
        row.last_reviewed_on = _today()
    status = changes.get("status")
    if status is not None:
        row.status = status
        if status == "open":
            row.resolved_on = None
        else:
            row.resolved_on = changes.get("resolved_on") or _today()
            if row.flag_id and status == "resolved":
                CrossCheckFlag.objects.filter(id=row.flag_id, state="disputed").update(
                    state="resolved", state_changed_at=get_clock().now()
                )
    row.save()
    confirmed = status == "resolved" and row.resolution_suggested_by_report_id is not None
    record_audit(
        audit,
        "credit.dispute.resolution_confirmed" if confirmed else "credit.dispute.updated",
        "credit_dispute",
        row.id,
        before=before,
        after={"status": row.status, "reference": row.reference},
    )
    reminders.reschedule(row.member_id)
    return row


def _corrected(dispute: Dispute, newer: BureauReport) -> bool:
    """Does the newer report of the same bureau no longer show what the dispute is about?"""
    accounts = {bytes(a.tradeline_key).hex(): a for a in newer.accounts.prefetch_related("months")}
    if dispute.enquiry_id:
        old = ReportEnquiry.objects.filter(id=dispute.enquiry_id).first()
        return (
            old is None
            or not ReportEnquiry.objects.filter(report=newer, enquiry_key=old.enquiry_key).exists()
        )
    if dispute.report_account_id:
        old_acct = ReportAccount.objects.filter(id=dispute.report_account_id).first()
        if old_acct is None:
            return True
        now = accounts.get(bytes(old_acct.tradeline_key).hex())
        return rules.account_corrected(
            now is not None, now is not None and now.match_state == "matched"
        )
    flag = CrossCheckFlag.objects.filter(id=dispute.flag_id).first()
    if flag is None:
        return True
    key = flag.subject_key.split(":")[0]
    now = accounts.get(key)
    if flag.kind in ("unknown_account", "possible_match_unconfirmed"):
        return rules.account_corrected(
            now is not None, now is not None and now.match_state == "matched"
        )
    if flag.kind == "late_payment":
        month = flag.subject_key.split(":", 1)[1] if ":" in flag.subject_key else ""
        days = None
        if now is not None:
            m = next(
                (x for x in now.months.all() if f"{x.month.year:04d}-{x.month.month:02d}" == month),
                None,
            )
            days = m.days_past_due if m else None
        return rules.late_month_corrected(now is not None, days)
    if flag.kind == "adverse_status":
        return rules.adverse_corrected(now is not None, now.status_class if now else None)
    return (
        not CrossCheckFlag.objects.filter(
            report=newer, kind=flag.kind, subject_key=flag.subject_key
        )
        .exclude(state="cleared")
        .exists()
    )


@transaction.atomic
def suggest_resolutions(report: BureauReport) -> int:
    """Mark open disputes of this bureau and member that this newer report appears to correct."""
    count = 0
    for dispute in Dispute.objects.filter(
        member_id=report.member_id,
        bureau=report.bureau,
        status="open",
        resolution_suggested_by_report_id=None,
    ):
        if dispute.raised_on >= (report.report_date or dispute.raised_on):
            continue
        if _corrected(dispute, report):
            dispute.resolution_suggested_by_report_id = report.id
            dispute.save(update_fields=["resolution_suggested_by_report_id"])
            count += 1
    return count

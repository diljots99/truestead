"""Enquiries: list, mark recognised or not, carry the mark to later reports (T076; FR-009)."""

from __future__ import annotations

import uuid

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import get_clock
from pfm.credit.application import access, crosscheck, errors
from pfm.credit.infrastructure.models import BureauReport, EnquiryMark, ReportEnquiry
from pfm.identity.application.membership import Actor


def get(actor: Actor, enquiry_id: uuid.UUID) -> ReportEnquiry:
    row: ReportEnquiry | None = (
        ReportEnquiry.objects.select_related("report").filter(id=enquiry_id).first()
    )
    if row is None or not access.can_view_member(actor, row.report.member_id):
        raise errors.NotFound("No such enquiry.")
    return row


def for_report(actor: Actor, report_id: uuid.UUID) -> list[ReportEnquiry]:
    report: BureauReport | None = BureauReport.objects.filter(id=report_id).first()
    if report is None or not access.can_view_member(actor, report.member_id):
        raise errors.NotFound("No such report.")
    return list(ReportEnquiry.objects.filter(report=report).order_by("-enquiry_date", "id"))


def list_for(
    actor: Actor, member_id: uuid.UUID | None = None, recognised: str | None = None
) -> list[ReportEnquiry]:
    qs = ReportEnquiry.objects.select_related("report").filter(
        report__member_id__in=access.visible_member_ids(actor), report__state="recorded"
    )
    if member_id:
        qs = qs.filter(report__member_id=member_id)
    if recognised:
        qs = qs.filter(recognised=recognised)
    return list(qs.order_by("-enquiry_date", "id"))


@transaction.atomic
def mark(actor: Actor, audit: AuditActor, enquiry_id: uuid.UUID, recognised: str) -> ReportEnquiry:
    row = get(actor, enquiry_id)
    if recognised not in ("recognised", "not_recognised"):
        raise errors.Invalid("An enquiry is either recognised or not recognised.")
    member = row.report.member_id
    previous = EnquiryMark.objects.filter(member_id=member, enquiry_key=row.enquiry_key).first()
    EnquiryMark.objects.update_or_create(
        member_id=member,
        enquiry_key=row.enquiry_key,
        defaults={
            "recognised": recognised,
            "marked_at": get_clock().now(),
            "marked_by": str(actor.user_id),
        },
    )
    record_audit(
        audit,
        "credit.enquiry.marked",
        "credit_report_enquiry",
        row.id,
        before={"recognised": previous.recognised if previous else "unmarked"},
        after={"recognised": recognised},
    )
    touched = set()
    for twin in ReportEnquiry.objects.select_related("report").filter(
        enquiry_key=row.enquiry_key, report__member_id=member
    ):
        twin.recognised = recognised
        twin.save(update_fields=["recognised"])
        touched.add(twin.report_id)
    for report in BureauReport.objects.filter(id__in=touched, state="recorded"):
        crosscheck.run(report, audit)
    row.refresh_from_db()
    return row

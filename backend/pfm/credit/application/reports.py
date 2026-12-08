"""Report orchestration (T029, T033, T102, T113): create, read, check, record, review, reassign.

Reading is all-or-nothing: a report that fails the reading check keeps its row in `needs_review`
and writes no account, enquiry, detail or flag. A recorded report is never edited.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.audit.application.services import SYSTEM, AuditActor, record_audit
from pfm.common.clock import get_clock
from pfm.common.problems import Problem
from pfm.common.tenancy import current_tenant_id
from pfm.credit.application import access, crosscheck, details, errors, ports, reminders, settings
from pfm.credit.domain import lenders, reference
from pfm.credit.domain.classify import classify, month_class
from pfm.credit.domain.reading_check import reading_check
from pfm.credit.domain.schema import ReadFailure, ReadResult
from pfm.credit.domain.tradeline import enquiry_input, report_ref_input, tradeline_input
from pfm.credit.infrastructure import crypto
from pfm.credit.infrastructure.models import (
    BureauReport,
    EnquiryMark,
    ReportAccount,
    ReportEnquiry,
    ReportPaymentMonth,
)
from pfm.documents.application import services as documents
from pfm.identity.application.membership import Actor


def _now() -> dt.datetime:
    return get_clock().now()


def today() -> dt.date:
    return get_clock().now().astimezone(dt.timezone(dt.timedelta(hours=5, minutes=30))).date()


def get(actor: Actor, report_id: uuid.UUID) -> BureauReport:
    report: BureauReport | None = BureauReport.objects.filter(id=report_id).first()
    if report is None or not access.can_view_member(actor, report.member_id):
        raise errors.NotFound("No such report.")
    return report


def list_for(
    actor: Actor,
    *,
    member_id: uuid.UUID | None = None,
    bureau: str | None = None,
    state: str | None = None,
) -> list[BureauReport]:
    qs = BureauReport.objects.filter(member_id__in=access.visible_member_ids(actor))
    if member_id:
        qs = qs.filter(member_id=member_id)
    if bureau:
        qs = qs.filter(bureau=bureau)
    if state:
        qs = qs.filter(state=state)
    return list(qs.order_by("-report_date", "-received_at", "id"))


def _enqueue(report_id: uuid.UUID) -> None:
    from pfm.credit.infrastructure import tasks

    tenant = current_tenant_id()
    transaction.on_commit(lambda: tasks.read_report.delay(str(tenant), str(report_id)))


@transaction.atomic
def create(
    actor: Actor | None,
    audit: AuditActor,
    document_id: uuid.UUID,
    member_id: uuid.UUID,
    bureau: str | None = None,
    source: str = "upload",
) -> BureauReport:
    """Assign a stored vault document to a member and start reading (FR-001)."""
    if actor is not None:
        access.require_member(actor, member_id)
    try:
        documents.get_document(document_id)
    except Problem:
        raise errors.NotFound("No such document in the vault.") from None
    if BureauReport.objects.filter(document_id=document_id).exists():
        raise errors.Conflict("This document already has a credit report.")
    if bureau is not None and bureau not in reference.load("bureau_scales_v1")["scales"]:
        raise errors.Invalid("That is not one of the four bureaus.")
    if not ports.directory().display_name(member_id):  # pragma: no cover - directory never empty
        raise errors.NotFound("No such member.")
    report: BureauReport = BureauReport.objects.create(
        member_id=member_id,
        document_id=document_id,
        bureau=bureau,
        source=source,
        received_at=_now(),
        state="reading",
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "credit.report.imported",
        "credit_report",
        report.id,
        after={"member_id": str(member_id), "source": source, "bureau": bureau},
    )
    _enqueue(report.id)
    return report


def create_from_collected(
    document_id: uuid.UUID, member_id: uuid.UUID, bureau: str | None = None
) -> BureauReport:
    """Called by mailbox collection for a watched sender (T113); the source is recorded as email."""
    return create(None, SYSTEM, document_id, member_id, bureau, source="email")


def _needs_review(
    report: BureauReport,
    comparisons: list[dict[str, Any]],
    result: ReadResult | None,
    audit: AuditActor,
    reader: Any,
) -> BureauReport:
    report.state = "needs_review"
    report.check_result = {"passed": False, "comparisons": comparisons}
    report.reader_id, report.reader_version, report.read_method = (
        reader.reader_id,
        reader.reader_version,
        reader.read_method,
    )
    if result is not None:
        report.bureau = result.bureau
        report.report_date = result.report_date
        report.score_status = "not_read"
        report.summary = _summary_json(result)
    report.save()
    record_audit(
        audit,
        "credit.report.state_changed",
        "credit_report",
        report.id,
        before={"state": "reading"},
        after={"state": "needs_review"},
    )
    return report


def _money(v: Decimal | None) -> str | None:
    return None if v is None else f"{v:f}"


def _summary_json(result: ReadResult) -> dict[str, Any]:
    s = result.summary
    return {
        "account_count": s.account_count if s.account_count is not None else len(result.accounts),
        "active_account_count": s.active_account_count,
        "closed_account_count": s.closed_account_count,
        "enquiry_count": s.enquiry_count if s.enquiry_count is not None else len(result.enquiries),
        "total_sanctioned": _money(s.total_sanctioned),
        "total_balance": _money(s.total_balance),
        "total_overdue": _money(s.total_overdue),
    }


def _identity(result: ReadResult, member_id: uuid.UUID) -> str:
    pan = next((d.value for d in result.details if d.kind == "pan"), None)
    known = ports.directory().pan_index(member_id)
    if pan is None or known is None:
        return "unverifiable"
    return "match" if crypto.pan_index(pan) == known else "mismatch"


def _record(report: BureauReport, result: ReadResult, check_json: dict[str, Any]) -> None:
    bureau = result.bureau
    marks = {
        bytes(m.enquiry_key): m.recognised
        for m in EnquiryMark.objects.filter(member_id=report.member_id)
    }
    aliases = settings.household_aliases()
    details.store(report, [(d.kind, d.value) for d in result.details])
    for position, acct in enumerate(result.accounts):
        c = classify(acct)
        row = ReportAccount.objects.create(
            report=report,
            tradeline_key=crypto.tradeline_key(
                tradeline_input(
                    bureau,
                    acct.lender_name,
                    acct.bureau_account_type,
                    acct.open_date,
                    acct.number_masked,
                )
            ),
            lender_name=acct.lender_name,
            lender_institution_code=lenders.resolve(acct.lender_name, aliases),
            bureau_account_type=acct.bureau_account_type,
            platform_kind=c.platform_kind,
            ownership=acct.ownership
            if acct.ownership in ("individual", "joint", "guarantor", "authorised_user")
            else "unknown",
            number_masked=acct.number_masked,
            number_last4=acct.number_last4,
            open_date=acct.open_date,
            close_date=acct.close_date,
            date_reported=acct.date_reported,
            sanctioned_amount=acct.sanctioned_amount,
            credit_limit=acct.credit_limit,
            current_balance=acct.current_balance,
            overdue_amount=acct.overdue_amount,
            bureau_status=acct.bureau_status,
            status_class=c.status_class,
            adverse_label=c.adverse_label,
            revolving=c.revolving,
            position=position,
        )
        for m in acct.months:
            ReportPaymentMonth.objects.create(
                report_account=row,
                month=m.month,
                days_past_due=m.days_past_due,
                status_code=m.status_code,
                month_class=month_class(m.days_past_due, m.status_code),
            )
    for enq in result.enquiries:
        key = crypto.enquiry_key(
            enquiry_input(bureau, enq.enquiry_date, enq.lender_name, enq.purpose, enq.amount)
        )
        ReportEnquiry.objects.create(
            report=report,
            enquiry_key=key,
            enquiry_date=enq.enquiry_date,
            lender_name=enq.lender_name,
            lender_institution_code=lenders.resolve(enq.lender_name, aliases),
            purpose=enq.purpose,
            amount=enq.amount,
            recognised=marks.get(key, "unmarked"),
        )
    report.bureau, report.report_date = bureau, result.report_date
    report.score_status = result.score_status
    report.score = result.score if result.score_status == "scored" else None
    report.score_min, report.score_max = (
        (result.score_min, result.score_max)
        if result.score_min is not None
        else reference.scale_for(bureau)
    )
    report.score_version_label = result.score_version_label
    report.summary = _summary_json(result)
    report.check_result = check_json
    report.identity_check = _identity(result, report.member_id)
    report.state, report.recorded_at = "recorded", _now()
    report.save()


@transaction.atomic
def process(report_id: uuid.UUID, audit: AuditActor = SYSTEM) -> BureauReport:
    """Read, check and record a report in one transaction (T029)."""
    report: BureauReport = BureauReport.objects.select_for_update().get(id=report_id)
    if report.state != "reading":
        return report
    reader = ports.reader()
    outcome = reader.read(report.document_id, report.bureau)
    if isinstance(outcome, ReadFailure):
        return _needs_review(
            report,
            [
                {
                    "name": "layout",
                    "expected": "a known report layout",
                    "found": outcome.reason,
                    "ok": False,
                    "location": None,
                }
            ],
            None,
            audit,
            reader,
        )
    ref = report_ref_input(
        outcome.bureau,
        outcome.report_ref,
        outcome.report_date,
        outcome.score,
        len(outcome.accounts),
        len(outcome.enquiries),
    )
    ref_hash = crypto.report_ref_hash(ref)
    original = (
        BureauReport.objects.filter(
            member_id=report.member_id,
            bureau=outcome.bureau,
            report_ref_hash=ref_hash,
            state__in=("recorded", "needs_review"),
        )
        .exclude(id=report.id)
        .first()
    )
    if original is not None:
        report.state, report.duplicate_of_id, report.bureau = (
            "duplicate",
            original.id,
            outcome.bureau,
        )
        report.report_date = outcome.report_date
        report.save()
        record_audit(
            audit,
            "credit.report.state_changed",
            "credit_report",
            report.id,
            before={"state": "reading"},
            after={"state": "duplicate", "of": str(original.id)},
        )
        return report
    report.report_ref_hash = ref_hash
    check = reading_check(outcome)
    report.reader_id, report.reader_version, report.read_method = (
        reader.reader_id,
        reader.reader_version,
        reader.read_method,
    )
    if not check.passed:
        return _needs_review(report, check.as_json()["comparisons"], outcome, audit, reader)
    _record(report, outcome, check.as_json())
    record_audit(
        audit,
        "credit.report.state_changed",
        "credit_report",
        report.id,
        before={"state": "reading"},
        after={"state": "recorded", "bureau": report.bureau, "accounts": len(outcome.accounts)},
    )
    crosscheck.run(report, audit)
    from pfm.credit.application import disputes, suggestions

    suggestions.generate(report)
    disputes.suggest_resolutions(report)
    reminders.reschedule(report.member_id)
    return report


@transaction.atomic
def rerun(actor: Actor, audit: AuditActor, report_id: uuid.UUID) -> BureauReport:
    report = get(actor, report_id)
    if report.state != "needs_review":
        raise errors.Conflict("Only a report waiting for review can be read again.")
    report.state, report.check_result = "reading", {}
    report.save()
    record_audit(
        audit,
        "credit.report.state_changed",
        "credit_report",
        report.id,
        before={"state": "needs_review"},
        after={"state": "reading"},
    )
    _enqueue(report.id)
    return report


@transaction.atomic
def reassign(
    actor: Actor, audit: AuditActor, report_id: uuid.UUID, member_id: uuid.UUID
) -> BureauReport:
    """Move a report to another member (owner only); the cross-check runs again (R15)."""
    access.require_owner(actor)
    report = get(actor, report_id)
    if report.state != "recorded":
        raise errors.Conflict("Only a recorded report can be moved.")
    if member_id not in access.visible_member_ids(actor):
        raise errors.NotFound("No such member.")
    previous = report.member_id
    report.member_id = member_id
    report.identity_check = _identity_for_stored(report)
    report.save()
    for model in (ReportAccount,):
        model.objects.filter(report=report).update(
            match_state="unknown",
            matched_record_ref=None,
            match_evidence={},
            match_decision_source=None,
        )
    report.flags.update(member_id=member_id)
    record_audit(
        audit,
        "credit.report.reassigned",
        "credit_report",
        report.id,
        before={"member_id": str(previous)},
        after={"member_id": str(member_id)},
    )
    crosscheck.run(report, audit)
    reminders.reschedule(previous)
    reminders.reschedule(member_id)
    return report


def _identity_for_stored(report: BureauReport) -> str:
    from pfm.credit.infrastructure.models import ReportPersonalDetail

    row = ReportPersonalDetail.objects.filter(report=report, kind="pan").first()
    known = ports.directory().pan_index(report.member_id)
    if row is None or known is None:
        return "unverifiable"
    return (
        "match"
        if crypto.pan_index(crypto.open_detail("pan", bytes(row.value_ct))) == known
        else "mismatch"
    )


@transaction.atomic
def supersede(
    actor: Actor, audit: AuditActor, report_id: uuid.UUID, reason: str = "corrected_report"
) -> BureauReport:
    access.require_owner(actor)
    report = get(actor, report_id)
    if report.state != "recorded":
        raise errors.Conflict("Only a recorded report can be superseded.")
    report.state, report.superseded_reason = "superseded", reason
    report.save()
    record_audit(
        audit, "credit.report.superseded", "credit_report", report.id, after={"reason": reason}
    )
    return report


@transaction.atomic
def mark_source_deleted(document_id: uuid.UUID, audit: AuditActor = SYSTEM) -> int:
    """The vault document was deleted: keep the score point, mark the report superseded (T102)."""
    rows = BureauReport.objects.filter(document_id=document_id, state="recorded")
    count = 0
    for report in rows:
        report.state, report.superseded_reason = "superseded", "source_deleted"
        report.save()
        record_audit(
            audit,
            "credit.report.superseded",
            "credit_report",
            report.id,
            after={"reason": "source_deleted"},
        )
        count += 1
    return count


@transaction.atomic
def purge(actor: Actor, audit: AuditActor, report_id: uuid.UUID) -> None:
    """'Delete all data from this report': its details, accounts, enquiries and flags go."""
    access.require_owner(actor)
    report = get(actor, report_id)
    from pfm.credit.infrastructure.models import Suggestion

    Suggestion.objects.filter(report_id=report.id).delete()
    member = report.member_id
    record_audit(
        audit, "credit.report.purged", "credit_report", report.id, after={"bureau": report.bureau}
    )
    report.delete()
    reminders.reschedule(member)


def deletion_impact(actor: Actor, report_id: uuid.UUID) -> dict[str, int]:
    """What deleting the source document would touch (F09 impact preview)."""
    report = get(actor, report_id)
    return {
        "accounts": report.accounts.count(),
        "enquiries": report.enquiries.count(),
        "flags": report.flags.count(),
        "personal_details": report.details.count(),
    }

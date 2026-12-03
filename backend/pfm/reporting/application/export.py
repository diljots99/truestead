"""Export: freeze, render, store, audit, atomically (T061, research R8, R9).

The report is frozen first so the file and the on-screen figures cannot differ. The file is rendered
fully in memory and stored in one transaction with the export record; a failure leaves no vault
document and the owner sees a plain-words reason.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import uuid
from typing import Any

from django.conf import settings
from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import get_clock
from pfm.common.problems import NotVisible, Problem
from pfm.identity.application.auth import ReauthenticationRequired
from pfm.identity.application.membership import Actor
from pfm.reporting.application import saved_reports
from pfm.reporting.application.generate import Generated
from pfm.reporting.domain.sharing_rules import reauth_ok
from pfm.reporting.infrastructure import render_pdf, render_xlsx, vault
from pfm.reporting.infrastructure.models import GeneratedReport, ReportExport

FORMATS = ("xlsx", "pdf")
EXTENSION = {"xlsx": "xlsx", "pdf": "pdf"}


class ExportError(Problem):
    code = "export_failed"
    title = "The export didn't finish"


def reauth_window() -> int:
    return int(getattr(settings, "REPORTS_REAUTH_WINDOW_SECONDS", 300))


def _filename(report: GeneratedReport, fmt: str) -> str:
    params = report.params
    period = params["period"]
    kind = params["type"].replace("_", "-")
    return f"truestead-{kind}-{period['start']}-to-{period['end']}.{EXTENSION[fmt]}"


def report_document(report: GeneratedReport) -> dict[str, Any]:
    """The stored result with its params, stamp and checks: what the renderers read."""
    return {
        "params": report.params,
        "stamp": {
            "generated_at": report.generated_at.isoformat(),
            "data_state": report.data_state,
            "to_date": report.to_date,
            "incomplete": report.incomplete,
            "valuation_dates": report.valuation_dates,
            "result_hash": report.result_hash,
        },
        "checks": report.checks,
        **report.result,
    }


def request(
    actor: Actor,
    *,
    report: GeneratedReport | None = None,
    generated: Generated | None = None,
    fmt: str,
    idempotency_key: str,
    reauthenticated_at: dt.datetime | None,
    audit: AuditActor,
) -> ReportExport:
    """Queue an export. Needs a recent re-authentication; a repeat of the same key returns the first."""
    if fmt not in FORMATS:
        raise ExportError("Choose Excel (xlsx) or PDF.")
    existing = ReportExport.objects.filter(idempotency_key=idempotency_key).first()
    if existing is not None:
        return existing  # type: ignore[no-any-return]
    now = get_clock().now()
    if reauthenticated_at is None or not reauth_ok(reauthenticated_at, now, reauth_window()):
        raise ReauthenticationRequired(
            "Re-authenticate (password, passkey or authenticator code) and try again."
        )
    with transaction.atomic():
        if report is None:
            assert generated is not None
            report = saved_reports.freeze(actor, generated)
        else:
            report = saved_reports.get(actor, report.id)
        row: ReportExport = ReportExport.objects.create(
            report=report,
            format=fmt,
            requested_by=str(actor.user_id),
            requested_at=now,
            reauthenticated_at=reauthenticated_at,
            idempotency_key=idempotency_key,
        )
        record_audit(
            audit,
            "export_request",
            "report_export",
            row.id,
            after={"format": fmt, "report": str(report.id)},
        )
    return row


def get(actor: Actor, export_id: uuid.UUID) -> ReportExport:
    row: ReportExport | None = (
        ReportExport.objects.filter(id=export_id).select_related("report").first()
    )
    if row is None:
        raise NotVisible("No such export.")
    if not actor.is_owner and row.requested_by != str(actor.user_id):
        raise NotVisible("No such export.")
    return row


def list_exports(actor: Actor) -> list[ReportExport]:
    qs = ReportExport.objects.select_related("report").order_by("-requested_at")
    return list(qs if actor.is_owner else qs.filter(requested_by=str(actor.user_id)))


def run(export_id: uuid.UUID, audit: AuditActor) -> ReportExport:
    """Render and store one queued export. Every failure ends as `failed` with a reason."""
    row: ReportExport = ReportExport.objects.select_related("report").get(id=export_id)
    if row.status != ReportExport.Status.QUEUED:
        return row
    row.status = ReportExport.Status.RUNNING
    row.save(update_fields=["status"])
    try:
        document = report_document(row.report)
        data = render_xlsx.render(document) if row.format == "xlsx" else render_pdf.render(document)
        with transaction.atomic():
            document_id = vault.store_export(data, _filename(row.report, row.format), audit)
            row.status = ReportExport.Status.SUCCEEDED
            row.document_id = document_id
            row.content_hash = hashlib.sha256(data).hexdigest()
            row.save(update_fields=["status", "document_id", "content_hash"])
            record_audit(
                audit,
                "export_success",
                "report_export",
                row.id,
                after={"document": str(document_id)},
            )
    except render_pdf.RendererUnavailable as exc:
        _fail(row, str(exc), audit)
    except Exception:  # the owner gets a plain reason; details stay in the logs
        _fail(row, "The file couldn't be made. Nothing was saved. Try again.", audit)
    final: ReportExport = ReportExport.objects.select_related("report").get(id=row.id)
    return final


def _fail(row: ReportExport, reason: str, audit: AuditActor) -> None:
    ReportExport.objects.filter(id=row.id).update(
        status=ReportExport.Status.FAILED, failure_reason=reason, document_id=None
    )
    record_audit(audit, "export_failure", "report_export", row.id, after={"reason": reason})


def content(actor: Actor, export_id: uuid.UUID, audit: AuditActor) -> tuple[bytes, str, str]:
    """The stored file for the owner (audited download). Verified against the stored hash."""
    row = get(actor, export_id)
    if row.status != ReportExport.Status.SUCCEEDED or row.document_id is None:
        raise NotVisible("That export isn't ready.")
    return _read_verified(row, audit, "export_download")


def _read_verified(row: ReportExport, audit: AuditActor, action: str) -> tuple[bytes, str, str]:
    stored = vault.read_export(row.document_id)  # type: ignore[arg-type]
    if stored is None:
        raise NotVisible("That file was removed.")
    data, filename = stored
    if hashlib.sha256(data).hexdigest() != row.content_hash:
        record_audit(audit, "export_integrity_alert", "report_export", row.id)
        raise ExportError("The stored file doesn't match its fingerprint, so it wasn't served.")
    record_audit(audit, action, "report_export", row.id)
    media = (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        if row.format == "xlsx"
        else "application/pdf"
    )
    return data, filename, media

"""Vault health and visible alerts (FR-032b, research R17)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.db.models import Count, Min

from pfm.common.clock import get_clock
from pfm.documents.infrastructure.models import BackupRun, Document, DocumentDetail, DocumentText

BACKUP_STALE = dt.timedelta(hours=36)


def _run(kind: str) -> dict[str, Any] | None:
    row = BackupRun.objects.filter(kind=kind).order_by("-started_at").first()
    if row is None:
        return None
    return {
        "kind": row.kind,
        "status": row.status,
        "started_at": row.started_at,
        "finished_at": row.finished_at,
        "documents_checked": row.documents_checked,
        "failures": row.failures,
        "reason": row.reason,
    }


def health() -> dict[str, Any]:
    now = get_clock().now()
    active = Document.objects.filter(lifecycle="active")
    statuses = dict(
        DocumentText.objects.filter(document__lifecycle="active")
        .values_list("status")
        .annotate(n=Count("pk"))
        .values_list("status", "n")
    )
    without_text = active.filter(text__isnull=True)
    statuses["pending"] = statuses.get("pending", 0) + without_text.filter(is_locked=False).count()
    statuses["locked"] = statuses.get("locked", 0) + without_text.filter(is_locked=True).count()
    integrity_failures = Document.objects.filter(
        fixity_ok=False, lifecycle__in=["active", "in_bin"]
    ).count()
    last_backup, last_restore = _run("backup"), _run("restore_test")
    alerts: list[dict[str, str]] = []
    good = (
        BackupRun.objects.filter(kind="backup", status="succeeded").order_by("-started_at").first()
    )
    if good is None or now - (good.finished_at or good.started_at) > BACKUP_STALE:
        alerts.append(
            {"code": "backup_stale", "message": "No successful backup in the last 36 hours."}
        )
    if last_backup and last_backup["status"] == "failed":
        alerts.append({"code": "backup_failed", "message": "The latest backup failed."})
    if last_restore and last_restore["status"] == "failed":
        alerts.append({"code": "restore_test_failed", "message": "The latest restore test failed."})
    if integrity_failures:
        alerts.append(
            {
                "code": "integrity_failure",
                "message": f"{integrity_failures} stored files failed their integrity check.",
            }
        )
    return {
        "documents": active.count(),
        "locked": active.filter(is_locked=True).count(),
        "quarantined": Document.objects.filter(lifecycle="quarantined").count(),
        "needs_details": DocumentDetail.objects.filter(
            document__lifecycle="active", doc_type__isnull=True
        ).count(),
        "extraction": statuses,
        "last_backup": last_backup,
        "last_restore_test": last_restore,
        "integrity": {
            "oldest_check_at": active.aggregate(m=Min("fixity_checked_at"))["m"],
            "failures": integrity_failures,
        },
        "alerts": alerts,
    }

"""The vault's audit vocabulary and the one helper that writes it (research R18, SC-008, SC-009).

File names are masked and no password or text can be passed in: the helper has no parameter for
either, and extra detail is limited to a fixed set of safe keys.
"""

from __future__ import annotations

from typing import Any

from pfm.audit.application.services import AuditActor, record_audit
from pfm.documents.infrastructure.models import Document

ACTIONS = frozenset(
    {
        "upload",
        "duplicate_upload",
        "quarantine",
        "quarantine_dismiss",
        "open",
        "download",
        "unlock",
        "unlock_failed",
        "delete",
        "restore",
        "purge",
        "permanent_delete",
        "details_update",
        "link",
        "unlink",
        "supersede",
        "unsupersede",
        "export_request",
        "export_complete",
        "fixity_failure",
        "save_password",
        "remove_password",
        "auto_unlock",
        "auto_unlock_failed",
        "extraction",
        "marker_set",
        "marker_cleared",
        "backup",
        "restore_test",
    }
)
_SAFE_DETAIL_KEYS = frozenset(
    {
        "sha256",
        "media_type",
        "size_bytes",
        "deduplicated",
        "target_type",
        "target_id",
        "count",
        "bytes",
        "reason",
        "state",
        "doc_type",
        "label",
        "status",
        "is_evidence",
        "signature",
        "lifecycle",
        "page",
        "version",
        "scope_doc_type",
        "source",
        "document_date",
        "issuer_name",
        "is_sensitive",
        "expires_on",
        "renew_by",
        "tags",
        "notes_changed",
        "supersedes_id",
        "details_version",
        "locator",
    }
)


class UnknownAuditAction(ValueError):
    pass


def _mask_filename(name: str) -> str:
    stem, dot, ext = name.rpartition(".")
    if not dot:
        return name[:1] + "***" if name else ""
    return f"{stem[:1]}***.{ext[:8]}"


def audit_document(
    actor: AuditActor,
    action: str,
    document: Document,
    *,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    filename: str | None = None,
) -> None:
    if action not in ACTIONS:
        raise UnknownAuditAction(action)

    def clean(values: dict[str, Any] | None) -> dict[str, Any] | None:
        if values is None:
            return None
        return {k: v for k, v in values.items() if k in _SAFE_DETAIL_KEYS}

    after_clean = clean(after) or {}
    if filename is not None:
        after_clean["filename"] = _mask_filename(filename)
    record_audit(
        actor, action, "document", document.id, before=clean(before), after=after_clean or None
    )

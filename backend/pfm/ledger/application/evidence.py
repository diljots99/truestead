"""Attachments, notes and fact status for an entry (FR-029, FR-030, FR-013, T087).

None of these change an entry's financial content. Evidence adds a `Verified` status row; a note
edit adds a new note version. Everything is audited.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import get_clock
from pfm.common.problems import Problem
from pfm.documents.application import services as documents
from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import EntryAttachment, EntryNote, EntryStatus, JournalEntry


class BadStatus(Problem):
    code = "invalid_status"
    title = "That status change isn't allowed"


@dataclass(frozen=True)
class AttachmentResult:
    attachment: EntryAttachment
    document: documents.Document
    deduplicated: bool


@transaction.atomic
def attach(
    entry: JournalEntry, data: bytes, filename: str, is_evidence: bool, audit: AuditActor
) -> AttachmentResult:
    """Attach a file. The same file again links the existing copy instead of storing a second."""
    stored = documents.upload(data, filename, audit)
    attachment, created = EntryAttachment.objects.get_or_create(
        entry=entry,
        document_id=stored.document.id,
        defaults={"is_evidence": is_evidence, "created_by": audit.actor_id},
    )
    if not created and is_evidence and not attachment.is_evidence:
        EntryAttachment.objects.filter(id=attachment.id).update(is_evidence=True)
        attachment.is_evidence = True
    if is_evidence and entry.state == JournalEntry.State.POSTED:
        repositories.add_status(
            entry,
            EntryStatus.Status.VERIFIED,
            "receipt attached",
            recorded_by=audit.actor_id,
            recorded_at=get_clock().now(),
            evidence_ref={"document_id": str(stored.document.id), "sha256": stored.document.sha256},
        )
    record_audit(
        audit,
        "attach",
        "journal_entry",
        entry.id,
        after={
            "document_id": str(stored.document.id),
            "sha256": stored.document.sha256,
            "is_evidence": attachment.is_evidence,
            "deduplicated": stored.deduplicated or not created,
        },
    )
    return AttachmentResult(attachment, stored.document, stored.deduplicated or not created)


def attachments_for(entry: JournalEntry) -> list[dict[str, object]]:
    rows = EntryAttachment.objects.filter(entry=entry).order_by("created_at", "id")
    by_id = {
        d.id: d for d in documents.Document.objects.filter(id__in=[r.document_id for r in rows])
    }
    return [
        {
            "document_id": str(row.document_id),
            "sha256": by_id[row.document_id].sha256,
            "media_type": by_id[row.document_id].media_type,
            "size_bytes": by_id[row.document_id].size_bytes,
            "original_filename": by_id[row.document_id].original_filename,
            "is_evidence": row.is_evidence,
        }
        for row in rows
    ]


@transaction.atomic
def set_note(entry: JournalEntry, text: str, audit: AuditActor) -> EntryNote:
    """Replace the note by adding a new version (the financial lines are never touched)."""
    last = EntryNote.objects.filter(entry=entry).order_by("-version").first()
    note: EntryNote = EntryNote.objects.create(
        entry=entry,
        version=(last.version if last else 0) + 1,
        text=text,
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "note",
        "journal_entry",
        entry.id,
        before={"version": last.version} if last else None,
        after={"version": note.version},
    )
    return note


def current_note(entry_id: uuid.UUID) -> str | None:
    row = EntryNote.objects.filter(entry_id=entry_id).order_by("-version").first()
    return row.text if row and row.text else None


@transaction.atomic
def set_status(
    entry: JournalEntry,
    status: str,
    reason: str,
    evidence_ref: dict[str, object] | None,
    audit: AuditActor,
) -> EntryStatus:
    """Record a status change with its reason; the previous status stays in the history."""
    if entry.state != JournalEntry.State.POSTED:
        raise BadStatus("Only a posted entry has a status. Post the draft first.")
    if not reason.strip():
        raise BadStatus("Say why the status changes, for example “receipt checked”.")
    if status not in EntryStatus.Status.values:
        raise BadStatus(f"{status!r} is not a status.")
    before = repositories.current_status(entry.id)
    row = repositories.add_status(
        entry,
        status,
        reason,
        recorded_by=audit.actor_id,
        recorded_at=get_clock().now(),
        evidence_ref=evidence_ref,
    )
    record_audit(
        audit,
        "status",
        "journal_entry",
        entry.id,
        before={"status": before},
        after={"status": status, "reason": reason},
    )
    return row


def status_history(entry_id: uuid.UUID) -> list[dict[str, str]]:
    return [
        {"status": r.status, "reason": r.reason, "recorded_at": r.recorded_at.isoformat()}
        for r in EntryStatus.objects.filter(entry_id=entry_id).order_by("recorded_at", "id")
    ]

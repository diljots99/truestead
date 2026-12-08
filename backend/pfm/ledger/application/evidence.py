"""Attachments, notes and fact status for an entry (FR-029, FR-030, FR-013, T087).

None of these change an entry's financial content. Evidence adds a `Verified` status row; a note
edit adds a new note version. Everything is audited.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import get_clock
from pfm.common.problems import Problem
from pfm.documents.application import links as document_links
from pfm.documents.application import services as documents
from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import EntryNote, EntryStatus, JournalEntry


class BadStatus(Problem):
    code = "invalid_status"
    title = "That status change isn't allowed"


@dataclass(frozen=True)
class AttachmentResult:
    attachment: document_links.DocumentLink
    document: documents.Document
    deduplicated: bool


@transaction.atomic
def attach(
    entry: JournalEntry, data: bytes, filename: str, is_evidence: bool, audit: AuditActor
) -> AttachmentResult:
    """Attach a file. The same file again links the existing copy instead of storing a second.

    The relationship lives in the vault's link table (F09 R4); `entry_attachment` is read-only.
    """
    stored = documents.upload(data, filename, audit)
    result = document_links.link(
        audit, stored.document.id, "journal_entry", entry.id, is_evidence=is_evidence
    )
    attachment = result.link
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
            "deduplicated": stored.deduplicated or not result.created,
        },
    )
    return AttachmentResult(attachment, stored.document, stored.deduplicated or not result.created)


def attachments_for(entry: JournalEntry) -> list[dict[str, object]]:
    """The entry's documents through the vault; a deleted source shows its marker (FR-030)."""
    return attachments_for_entries([entry.id]).get(entry.id, [])


def attachments_for_entries(
    entry_ids: Iterable[uuid.UUID],
) -> dict[uuid.UUID, list[dict[str, object]]]:
    """`attachments_for` for many entries in one query (an entry with none is absent)."""
    return {
        entry_id: [
            {
                "document_id": row["document_id"],
                "sha256": row["sha256"],
                "media_type": row["media_type"],
                "size_bytes": row["size_bytes"],
                "original_filename": row["original_filename"],
                "is_evidence": row["is_evidence"],
                "source_document_deleted": row["state"] == "document_deleted",
                "marker": row["marker"],
            }
            for row in rows
        ]
        for entry_id, rows in document_links.for_targets("journal_entry", entry_ids).items()
    }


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


def current_notes(entry_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
    """The latest non-empty note of each entry that has one, in one query."""
    latest: dict[uuid.UUID, str] = {}
    for row in EntryNote.objects.filter(entry_id__in=list(entry_ids)).order_by("version"):
        latest[row.entry_id] = row.text  # a later version replaces an earlier one, even a blank
    return {entry_id: text for entry_id, text in latest.items() if text}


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


def status_histories(entry_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, list[dict[str, str]]]:
    """Every status change of each entry that has any, oldest first, in one query."""
    found: dict[uuid.UUID, list[dict[str, str]]] = {}
    rows = EntryStatus.objects.filter(entry_id__in=list(entry_ids)).order_by("recorded_at", "id")
    for r in rows:
        found.setdefault(r.entry_id, []).append(
            {"status": r.status, "reason": r.reason, "recorded_at": r.recorded_at.isoformat()}
        )
    return found

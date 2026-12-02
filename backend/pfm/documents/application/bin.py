"""Delete, restore and purge (FR-029, FR-030, research R15).

Delete moves a document to a 30-day bin. A document linked to anything but a person is a heavy
delete: it needs recent re-authentication and the impact token from the preview, and every link
flips to "source document deleted" with the fingerprint, type and date kept. Purge removes the
bytes and everything else, checks the object is gone, and writes a tombstone for the backup job.
"""

from __future__ import annotations

import uuid
from typing import Any

from django.conf import settings
from django.db import transaction

from pfm.audit.application.services import SYSTEM, AuditActor
from pfm.common.clock import get_clock
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.documents.application import access, links
from pfm.documents.application import audit as vault_audit
from pfm.documents.domain import impact, retention
from pfm.documents.infrastructure.models import (
    BackupTombstone,
    Document,
    DocumentDetail,
    DocumentFilename,
    DocumentLink,
    DocumentSearch,
    DocumentSuggestion,
    DocumentText,
)
from pfm.documents.infrastructure.storage import get_store
from pfm.identity.application.auth import ReauthenticationRequired
from pfm.identity.application.membership import Actor


class ConfirmationRequired(Problem):
    code = "confirmation_required"
    title = "Confirm what this delete affects first"


class ImpactChanged(Conflict):
    code = "impact_changed"
    title = "The links changed since you looked"


class OwnerOnlyDelete(Problem):
    status = 403
    code = "owner_only"
    title = "Only the owner can delete a document that supports records"


class AckRequired(Problem):
    code = "confirmation_required"
    title = "Confirm you know backups keep the file for a while"


class PurgeFailed(Exception):
    pass


def _links(document: Document) -> list[DocumentLink]:
    return list(DocumentLink.objects.filter(document=document).order_by("created_at", "id"))


def deletion_impact(actor: Actor, document_id: uuid.UUID) -> dict[str, Any]:
    document = access.require_visible(actor, document_id)
    rows = _links(document)
    shown = links.links_for_document(document.id)
    in_chain = DocumentDetail.objects.filter(supersedes=document).exists() or bool(
        DocumentDetail.objects.filter(document=document, supersedes__isnull=False).exists()
    )
    return {
        "requires_confirmation": impact.is_heavy(r.target_type for r in rows),
        "links": shown,
        "evidence_count": sum(1 for r in rows if r.is_evidence),
        "in_version_chain": in_chain,
        "backup_retention_days": settings.BACKUP_RETENTION_DAYS,
        "purge_after": retention.purge_at(get_clock().now(), settings.BIN_RETENTION_DAYS),
        "impact_token": impact.impact_token(str(r.id) for r in rows),
    }


def delete(
    actor: Actor,
    audit: AuditActor,
    document_id: uuid.UUID,
    *,
    recent_reauth: bool,
    confirm_token: str | None,
) -> Document:
    document = access.require_visible(actor, document_id)
    rows = _links(document)
    now = get_clock().now()
    with transaction.atomic():
        if impact.is_heavy(r.target_type for r in rows):
            if not actor.is_owner:
                raise OwnerOnlyDelete("Ask the household owner to delete this document.")
            if not recent_reauth:
                raise ReauthenticationRequired(
                    "Re-authenticate (password, passkey or authenticator code) and try again."
                )
            if not confirm_token:
                raise ConfirmationRequired("Review what this delete affects, then confirm.")
            if confirm_token != impact.impact_token(str(r.id) for r in rows):
                raise ImpactChanged("The links changed. Look at what it affects again.")
        detail = DocumentDetail.objects.filter(document=document).first()
        Document.objects.filter(id=document.id).update(
            lifecycle="in_bin", binned_at=now, binned_by=audit.actor_id
        )
        for row in rows:
            DocumentLink.objects.filter(id=row.id).update(
                state="document_deleted",
                marker_sha256=document.sha256,
                marker_doc_type=detail.doc_type if detail else None,
                marker_document_date=detail.document_date if detail else None,
                marker_deleted_at=now,
                marker_deleted_by=audit.actor_id,
            )
        document.refresh_from_db()
        vault_audit.audit_document(audit, "delete", document, after={"count": len(rows)})
        if rows:
            vault_audit.audit_document(audit, "marker_set", document, after={"count": len(rows)})
    return document


def list_bin(actor: Actor) -> list[Document]:
    qs = Document.objects.filter(lifecycle="in_bin").order_by("-binned_at")
    return list(qs if actor.is_owner else qs.filter(created_by=str(actor.user_id)))


def _binned(actor: Actor, document_id: uuid.UUID) -> Document:
    document: Document | None = Document.objects.filter(id=document_id, lifecycle="in_bin").first()
    if document is None or (not actor.is_owner and document.created_by != str(actor.user_id)):
        raise NotVisible("No such document in the bin.")
    return document


def restore(actor: Actor, audit: AuditActor, document_id: uuid.UUID) -> Document:
    """Back to active, or merged into an active copy of the same file."""
    document = _binned(actor, document_id)
    active: Document | None = Document.objects.filter(
        sha256=document.sha256, lifecycle="active"
    ).first()
    with transaction.atomic():
        if active is None:
            Document.objects.filter(id=document.id).update(
                lifecycle="active", binned_at=None, binned_by=None
            )
            DocumentLink.objects.filter(document=document).update(
                state="active",
                marker_sha256=None,
                marker_doc_type=None,
                marker_document_date=None,
                marker_deleted_at=None,
                marker_deleted_by=None,
            )
            document.refresh_from_db()
            vault_audit.audit_document(audit, "restore", document)
            vault_audit.audit_document(audit, "marker_cleared", document)
            return document
        _merge_into(document, active)
        vault_audit.audit_document(
            audit, "restore", active, after={"reason": "merged with an existing copy"}
        )
        purge(document, audit, reason="merged")
        return active


def _merge_into(binned: Document, active: Document) -> None:
    for row in _links(binned):
        twin = DocumentLink.objects.filter(
            document=active, target_type=row.target_type, target_id=row.target_id
        )
        twin = (
            twin.filter(locator__isnull=True)
            if row.locator is None
            else twin.filter(locator=row.locator)
        )
        if twin.exists():
            DocumentLink.objects.filter(id=row.id).delete()
            continue
        DocumentLink.objects.filter(id=row.id).update(
            document=active,
            state="active",
            marker_sha256=None,
            marker_doc_type=None,
            marker_document_date=None,
            marker_deleted_at=None,
            marker_deleted_by=None,
        )
    known = set(active.filenames.values_list("filename", flat=True))
    for name in binned.filenames.values_list("filename", flat=True):
        if name not in known:
            DocumentFilename.objects.get_or_create(document=active, filename=name)
    DocumentDetail.objects.filter(supersedes=binned).update(supersedes=active)
    own = DocumentDetail.objects.filter(document=binned).first()
    mine = DocumentDetail.objects.filter(document=active).first()
    if own and own.supersedes_id and mine and mine.supersedes_id is None:
        supersedes_id = own.supersedes_id
        DocumentDetail.objects.filter(document=binned).update(supersedes=None)
        DocumentDetail.objects.filter(document=active).update(supersedes_id=supersedes_id)
    from pfm.documents.application import extraction

    extraction.reindex(active)


def purge(document: Document, audit: AuditActor = SYSTEM, *, reason: str = "retention") -> bool:
    """Remove the bytes and everything derived from them. Returns whether removal was verified."""
    if document.lifecycle != "in_bin":
        raise PurgeFailed("Only a document in the bin can be purged.")
    key = document.storage_key
    assert key is not None
    store = get_store()
    store.delete(key)
    verified = not store.exists(key)
    now = get_clock().now()
    with transaction.atomic():
        DocumentText.objects.filter(document=document).delete()
        DocumentSearch.objects.filter(document=document).delete()
        DocumentSuggestion.objects.filter(document=document).delete()
        DocumentFilename.objects.filter(document=document).delete()
        _bridge_chain(document)
        DocumentDetail.objects.filter(document=document).update(
            issuer_name=None,
            issuer_key=None,
            notes="",
            tags=[],
            expires_on=None,
            renew_by=None,
            supersedes=None,
            is_sensitive=False,
        )
        Document.objects.filter(id=document.id).update(
            lifecycle="purged",
            storage_key=None,
            wrapped_data_key=None,
            purged_at=now,
            original_filename="",
        )
        BackupTombstone.objects.update_or_create(storage_key=key, defaults={"purged_at": now})
        document.refresh_from_db()
        vault_audit.audit_document(
            audit,
            "purge",
            document,
            after={"reason": reason, "state": "verified" if verified else "not_verified"},
        )
    return verified


def _bridge_chain(document: Document) -> None:
    """Keep the chain linear: the successor now replaces this document's predecessor."""
    own = DocumentDetail.objects.filter(document=document).first()
    older = own.supersedes_id if own else None
    if own and older:
        DocumentDetail.objects.filter(document=document).update(supersedes=None)
    DocumentDetail.objects.filter(supersedes=document).update(supersedes_id=older)


def purge_now(
    actor: Actor,
    audit: AuditActor,
    document_id: uuid.UUID,
    *,
    recent_reauth: bool,
    acknowledged: bool,
) -> bool:
    """Delete permanently from the bin: re-authentication and the retention acknowledgement."""
    document = _binned(actor, document_id)
    if not recent_reauth:
        raise ReauthenticationRequired(
            "Re-authenticate (password, passkey or authenticator code) and try again."
        )
    if not acknowledged:
        raise AckRequired(
            f"Backups may keep this file for up to {settings.BACKUP_RETENTION_DAYS} days."
        )
    vault_audit.audit_document(audit, "permanent_delete", document)
    return purge(document, audit, reason="owner request")


def purge_due() -> int:
    """Daily: purge every document that has been in the bin for the retention period."""
    now = get_clock().now()
    count = 0
    for document in Document.objects.filter(lifecycle="in_bin"):
        if document.binned_at and retention.is_purge_due(
            document.binned_at, now, settings.BIN_RETENTION_DAYS
        ):
            purge(document)
            count += 1
    return count

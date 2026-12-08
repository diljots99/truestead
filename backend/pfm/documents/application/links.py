"""Document-to-record links, in both directions (FR-014 to FR-017, research R3).

Every link is audited. A link is made only to an active document and to a record the owning
module's registered target says exists (and, when an actor is given, that the actor can see).
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from django.db import IntegrityError, transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import NotVisible, Problem
from pfm.documents.application import targets
from pfm.documents.infrastructure.models import Document, DocumentLink
from pfm.identity.application.membership import Actor

__all__ = [
    "BadLocator",
    "DocumentLink",
    "LinkResult",
    "NotLinkable",
    "for_target",
    "get_link",
    "link",
    "link_new",
    "links_for_document",
    "marker_for",
    "unlink",
]
LOCATOR_KEYS = frozenset({"page", "row", "reference"})


class BadLocator(Problem):
    code = "invalid_locator"
    title = "That page or row reference isn't valid"


class NotLinkable(Problem):
    code = "document_not_active"
    title = "Only a stored document can be linked"


@dataclass(frozen=True)
class LinkResult:
    link: DocumentLink
    created: bool


def _clean_locator(locator: dict[str, Any] | None) -> dict[str, Any] | None:
    if not locator:
        return None
    if set(locator) - LOCATOR_KEYS:
        raise BadLocator("A locator can hold only a page, a row or a reference.")
    page, row = locator.get("page"), locator.get("row")
    for value in (page, row):
        if value is not None and (
            not isinstance(value, int) or isinstance(value, bool) or value < 1
        ):
            raise BadLocator("Page and row are whole numbers from 1.")
    reference = locator.get("reference")
    if reference is not None and (not isinstance(reference, str) or len(reference) > 200):
        raise BadLocator("A reference is up to 200 characters of text.")
    return dict(locator)


def _same_place(document: Document, target_type: str, target_id: uuid.UUID, locator: Any) -> Any:
    """The existing link at this exact place (a missing locator is SQL NULL, not JSON null)."""
    qs = DocumentLink.objects.filter(
        document=document, target_type=target_type, target_id=target_id
    )
    return qs.filter(locator__isnull=True) if locator is None else qs.filter(locator=locator)


def link(
    audit: AuditActor,
    document_id: uuid.UUID,
    target_type: str,
    target_id: uuid.UUID,
    *,
    locator: dict[str, Any] | None = None,
    is_evidence: bool = False,
    actor: Actor | None = None,
) -> LinkResult:
    target = targets.get(target_type)
    cleaned = _clean_locator(locator)
    document = Document.objects.filter(id=document_id).first()
    if document is None:
        raise NotVisible("No such document.")
    if document.lifecycle != "active":
        raise NotLinkable("This document is not in your vault any more.")
    if not target.exists(target_id) or (
        actor is not None and target_id not in target.visible_to(actor, [target_id])
    ):
        raise NotVisible("No such record.")
    with transaction.atomic():
        existing = _same_place(document, target_type, target_id, cleaned).first()
        if existing is not None:
            if is_evidence and not existing.is_evidence:
                DocumentLink.objects.filter(id=existing.id).update(is_evidence=True)
                existing.is_evidence = True
            return LinkResult(existing, created=False)
        try:
            with transaction.atomic():
                created = DocumentLink.objects.create(
                    document=document,
                    target_type=target_type,
                    target_id=target_id,
                    locator=cleaned,
                    is_evidence=is_evidence,
                    created_by=audit.actor_id,
                )
        except IntegrityError:  # a concurrent identical link won
            return LinkResult(
                _same_place(document, target_type, target_id, cleaned).get(), created=False
            )
        record_audit(
            audit,
            "link",
            "document",
            document.id,
            after={
                "target_type": target_type,
                "target_id": str(target_id),
                "locator": cleaned,
                "is_evidence": is_evidence,
            },
        )
    return LinkResult(created, created=True)


def link_new(
    audit: AuditActor,
    document_id: uuid.UUID,
    target_type: str,
    items: Sequence[tuple[uuid.UUID, dict[str, Any] | None]],
    *,
    is_evidence: bool = False,
) -> int:
    """Link a document to records the caller has just created in this transaction, in bulk.

    Because the records are new, nothing is linked to them yet and they exist, so the per-record
    existence and duplicate checks of `link` are skipped: one query reads the document and one
    inserts every link. Returns how many links were made."""
    targets.get(target_type)  # the kind must be one a module registered
    cleaned = [(target_id, _clean_locator(locator)) for target_id, locator in items]
    document = Document.objects.filter(id=document_id).first()
    if document is None:
        raise NotVisible("No such document.")
    if document.lifecycle != "active":
        raise NotLinkable("This document is not in your vault any more.")
    with transaction.atomic():
        DocumentLink.objects.bulk_create(
            [
                DocumentLink(
                    tenant_id=document.tenant_id,
                    document=document,
                    target_type=target_type,
                    target_id=target_id,
                    locator=locator,
                    is_evidence=is_evidence,
                    created_by=audit.actor_id,
                )
                for target_id, locator in cleaned
            ]
        )
        for target_id, locator in cleaned:
            record_audit(
                audit,
                "link",
                "document",
                document.id,
                after={
                    "target_type": target_type,
                    "target_id": str(target_id),
                    "locator": locator,
                    "is_evidence": is_evidence,
                },
            )
    return len(cleaned)


def unlink(audit: AuditActor, link_id: uuid.UUID) -> None:
    row = DocumentLink.objects.filter(id=link_id).first()
    if row is None:
        raise NotVisible("No such link.")
    with transaction.atomic():
        record_audit(
            audit,
            "unlink",
            "document",
            row.document_id,
            before={
                "target_type": row.target_type,
                "target_id": str(row.target_id),
                "locator": row.locator,
                "is_evidence": row.is_evidence,
            },
        )
        DocumentLink.objects.filter(id=row.id).delete()


def _labels(rows: list[DocumentLink]) -> dict[tuple[str, uuid.UUID], str]:
    out: dict[tuple[str, uuid.UUID], str] = {}
    by_kind: dict[str, list[uuid.UUID]] = {}
    for row in rows:
        by_kind.setdefault(row.target_type, []).append(row.target_id)
    for kind, ids in by_kind.items():
        if kind not in targets.kinds():
            continue  # its module is not installed (yet): show the link without a name
        for target_id, label in targets.get(kind).labels(ids).items():
            out[(kind, target_id)] = label
    return out


def links_for_document(document_id: uuid.UUID) -> list[dict[str, Any]]:
    rows = list(DocumentLink.objects.filter(document_id=document_id).order_by("created_at", "id"))
    labels = _labels(rows)
    return [
        {
            "id": str(r.id),
            "target_type": r.target_type,
            "target_id": str(r.target_id),
            "label": labels.get((r.target_type, r.target_id), ""),
            "locator": r.locator,
            "is_evidence": r.is_evidence,
            "state": r.state,
            "marker": marker_for(r),
            "created_at": r.created_at,
            "document_id": str(r.document_id),
        }
        for r in rows
    ]


def marker_for(row: DocumentLink) -> dict[str, Any] | None:
    if row.state != "document_deleted":
        return None
    return {
        "sha256": row.marker_sha256,
        "doc_type": row.marker_doc_type,
        "document_date": row.marker_document_date,
        "deleted_at": row.marker_deleted_at,
        "deleted_by": row.marker_deleted_by,
    }


def get_link(link_id: uuid.UUID) -> DocumentLink:
    row: DocumentLink | None = DocumentLink.objects.filter(id=link_id).first()
    if row is None:
        raise NotVisible("No such link.")
    return row


def for_target(target_type: str, target_id: uuid.UUID) -> list[dict[str, Any]]:
    """Documents linked to a record (the other direction), with a marker for deleted sources."""
    return for_targets(target_type, [target_id]).get(target_id, [])


def for_targets(
    target_type: str, target_ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, list[dict[str, Any]]]:
    """`for_target` for many records in one query (a record with no documents is absent)."""
    rows = list(
        DocumentLink.objects.filter(target_type=target_type, target_id__in=list(target_ids))
        .select_related("document")
        .order_by("created_at", "id")
    )
    result: dict[uuid.UUID, list[dict[str, Any]]] = {}
    for r in rows:
        d = r.document
        result.setdefault(r.target_id, []).append(
            {
                "link_id": str(r.id),
                "document_id": str(d.id),
                "sha256": r.marker_sha256 or d.sha256,
                "media_type": d.media_type,
                "size_bytes": d.size_bytes,
                "original_filename": d.original_filename,
                "locator": r.locator,
                "is_evidence": r.is_evidence,
                "state": r.state,
                "marker": marker_for(r),
                "created_at": r.created_at,
            }
        )
    return result

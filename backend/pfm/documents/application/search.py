"""Browse documents: filters, ordering and cursor pagination (FR-021, FR-022).

Text search (`q`) is added with extraction. Binned, purged and quarantined documents never appear
in a normal listing (FR-022); a member sees only what FR-033 allows.
"""

from __future__ import annotations

import base64
import datetime as dt
import json
import uuid
from dataclasses import dataclass, field
from typing import Any

from django.db.models import F, QuerySet

from pfm.common.problems import Problem
from pfm.documents.application import access, readmodel
from pfm.documents.infrastructure.models import Document, DocumentDetail, DocumentLink
from pfm.identity.application.membership import Actor

PAGE_SIZE = 50


class BadQuery(Problem):
    code = "invalid_query"
    title = "That search or filter isn't valid"


@dataclass
class Filters:
    q: str = ""
    doc_type: str | None = None
    issuer: str | None = None
    date_from: dt.date | None = None
    date_to: dt.date | None = None
    linked_to_type: str | None = None
    linked_to_id: uuid.UUID | None = None
    person_id: uuid.UUID | None = None
    tag: str | None = None
    is_sensitive: bool | None = None
    is_locked: bool | None = None
    needs_details: bool | None = None
    extraction_status: str | None = None
    expiring_before: dt.date | None = None
    include_superseded: bool = False
    lifecycle: str = "active"
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class Page:
    results: list[dict[str, Any]]
    next_cursor: str | None


def _encode(offset: int) -> str:
    return base64.urlsafe_b64encode(json.dumps({"o": offset}).encode()).decode()


def _decode(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        offset = int(json.loads(base64.urlsafe_b64decode(cursor.encode()))["o"])
    except (ValueError, KeyError, TypeError):
        raise BadQuery("That page link isn't valid.") from None
    if offset < 0:
        raise BadQuery("That page link isn't valid.")
    return offset


def _linked(ids: QuerySet[DocumentLink], flt: Filters) -> QuerySet[DocumentLink]:
    if flt.linked_to_type:
        ids = ids.filter(target_type=flt.linked_to_type)
    if flt.linked_to_id:
        ids = ids.filter(target_id=flt.linked_to_id)
    return ids


def base_queryset(actor: Actor, flt: Filters) -> QuerySet[DocumentDetail]:
    if flt.lifecycle == "quarantined":
        if not actor.is_owner:
            return DocumentDetail.objects.none()
        documents = Document.objects.filter(lifecycle="quarantined")
    else:
        documents = access.visible_documents(actor)
    qs = DocumentDetail.objects.filter(document__in=documents).select_related("document")
    if flt.doc_type:
        qs = qs.filter(doc_type=flt.doc_type)
    if flt.issuer:
        from pfm.documents.application.details import issuer_key

        qs = qs.filter(issuer_key=issuer_key(flt.issuer))
    if flt.date_from:
        qs = qs.filter(document_date__gte=flt.date_from)
    if flt.date_to:
        qs = qs.filter(document_date__lte=flt.date_to)
    if flt.tag:
        qs = qs.filter(tags__contains=[flt.tag.strip().lower()])
    if flt.is_sensitive is not None:
        qs = qs.filter(is_sensitive=flt.is_sensitive)
    if flt.is_locked is not None:
        qs = qs.filter(document__is_locked=flt.is_locked)
    if flt.needs_details:
        qs = qs.filter(doc_type__isnull=True)
    if flt.expiring_before:
        qs = qs.filter(expires_on__lte=flt.expiring_before) | qs.filter(
            renew_by__lte=flt.expiring_before
        )
    if flt.linked_to_type or flt.linked_to_id:
        qs = qs.filter(
            document_id__in=_linked(DocumentLink.objects.all(), flt).values("document_id")
        )
    if flt.person_id:
        qs = qs.filter(
            document_id__in=DocumentLink.objects.filter(
                target_type="person", target_id=flt.person_id
            ).values("document_id")
        )
    if not flt.include_superseded:
        qs = qs.exclude(
            document_id__in=DocumentDetail.objects.filter(supersedes__isnull=False).values(
                "supersedes_id"
            )
        )
    return qs


def list_documents(
    actor: Actor, flt: Filters, cursor: str | None = None, limit: int = PAGE_SIZE
) -> Page:
    """Newest document date first; unknown dates fall back to the upload time, last."""
    offset = _decode(cursor)
    qs = base_queryset(actor, flt).order_by(
        F("document_date").desc(nulls_last=True),
        F("document__created_at").desc(),
        "document_id",
    )
    rows = list(qs[offset : offset + limit + 1])
    more = len(rows) > limit
    rows = rows[:limit]
    counts = readmodel.link_counts([r.document_id for r in rows])
    results = [readmodel.summary(r.document, r, counts.get(r.document_id, 0)) for r in rows]
    return Page(results, _encode(offset + limit) if more else None)

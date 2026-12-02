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

from django.db.models import F, Q, QuerySet

from pfm.common.problems import Problem
from pfm.common.tenancy import current_tenant_id
from pfm.documents.application import access, extraction, indexing, readmodel
from pfm.documents.domain.tokenise import Token, tokenise
from pfm.documents.infrastructure.models import (
    Document,
    DocumentDetail,
    DocumentLink,
    DocumentSearch,
    DocumentText,
)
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


@dataclass
class Query:
    """A parsed search: every term must match; a quoted phrase must match adjacently."""

    terms: list[str]  # folded words, AND-ed
    phrases: list[list[str]]  # folded words in order

    @property
    def words(self) -> set[str]:
        return set(self.terms) | {w for phrase in self.phrases for w in phrase}

    def tsquery(self, tenant_id: uuid.UUID) -> str:
        def h(word: str) -> str:
            return f"'{indexing.blind(tenant_id, word)}'"

        parts = [h(w) for w in self.terms]
        parts += ["(" + " <-> ".join(h(w) for w in phrase) + ")" for phrase in self.phrases]
        return " & ".join(parts)


def parse_query(q: str) -> Query:
    terms: list[str] = []
    phrases: list[list[str]] = []
    pieces = q.split('"')
    for i, piece in enumerate(pieces):
        words = [t.text for t in tokenise(piece)]
        if i % 2 == 1 and i < len(pieces) - 1 and len(words) > 1:
            phrases.append(words)
        else:
            terms += words
    if not terms and not phrases:
        raise BadQuery("Type at least one word to look for.")
    return Query(terms, phrases)


def _ranked_ids(query: Query) -> dict[uuid.UUID, float]:
    tsq = query.tsquery(current_tenant_id())
    rows = DocumentSearch.objects.extra(
        select={"rank": "ts_rank_cd(vector, %s::tsquery)"},
        select_params=[tsq],
        where=["vector @@ %s::tsquery"],
        params=[tsq],
    ).values_list("document_id", "rank")
    return {doc_id: float(rank) for doc_id, rank in rows}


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
    actor: Actor,
    flt: Filters,
    cursor: str | None = None,
    limit: int = PAGE_SIZE,
    reveal: bool = False,
) -> Page:
    """Newest document date first; unknown dates fall back to the upload time, last."""
    offset = _decode(cursor)
    qs = base_queryset(actor, flt)
    query = parse_query(flt.q) if flt.q.strip() else None
    ranks: dict[uuid.UUID, float] = {}
    if query is not None:
        ranks = _ranked_ids(query)
        qs = qs.filter(document_id__in=list(ranks))
    if flt.extraction_status:
        qs = qs.filter(document__in=_with_status(flt.extraction_status))
    ordered = qs.order_by(
        F("document_date").desc(nulls_last=True), F("document__created_at").desc(), "document_id"
    )
    if query is not None:
        everything = list(ordered)
        everything.sort(key=lambda r: -ranks[r.document_id])
        rows = everything[offset : offset + limit + 1]
    else:
        rows = list(ordered[offset : offset + limit + 1])
    more = len(rows) > limit
    rows = rows[:limit]
    counts = readmodel.link_counts([r.document_id for r in rows])
    results = [readmodel.summary(r.document, r, counts.get(r.document_id, 0)) for r in rows]
    if query is not None:
        for item, row in zip(results, rows, strict=True):
            item["snippets"], item["snippets_withheld"] = snippets_for(
                row.document, row, query, reveal
            )
    return Page(results, _encode(offset + limit) if more else None)


def _with_status(status: str) -> QuerySet[Document]:
    texts = DocumentText.objects.filter(status=status).values("document_id")
    if status == "pending":  # no text row yet also counts as pending (unless locked)
        return Document.objects.filter(
            Q(id__in=texts) | (Q(text__isnull=True) & Q(is_locked=False))
        )
    if status == "locked":
        return Document.objects.filter(Q(id__in=texts) | (Q(text__isnull=True) & Q(is_locked=True)))
    return Document.objects.filter(id__in=texts)


SNIPPET_CHARS = 160


def _excerpt(page_text: str, hits: list[Token]) -> tuple[str, list[dict[str, int]]]:
    first = hits[0]
    start = max(0, first.start - SNIPPET_CHARS // 2)
    end = min(len(page_text), start + SNIPPET_CHARS)
    text = page_text[start:end]
    ranges = [
        {"start": t.start - start, "end": t.end - start}
        for t in hits
        if t.start >= start and t.end <= end
    ]
    return text, ranges


def snippets_for(
    document: Document, detail: DocumentDetail, query: Query, reveal: bool
) -> tuple[list[dict[str, Any]], bool]:
    """Short excerpts with highlight ranges, decrypting only this result's text (R11, R13).

    A sensitive document's excerpts are withheld until the caller has recently re-authenticated.
    """
    if detail.is_sensitive and not reveal:
        return [], True
    row = DocumentText.objects.filter(document=document).first()
    if row is None or row.sealed_text is None:
        return [], False
    wanted = query.words
    out: list[dict[str, Any]] = []
    for number, page_text in enumerate(
        extraction.open_text(document, row).split(indexing.PAGE_BREAK), 1
    ):
        hits = [t for t in tokenise(page_text) if t.text in wanted]
        if hits:
            text, ranges = _excerpt(page_text, hits)
            out.append({"page": number, "text": text, "ranges": ranges})
        if len(out) == 3:
            break
    return out, False

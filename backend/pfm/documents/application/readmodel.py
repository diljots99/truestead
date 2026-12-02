"""Document read models shaped like the contract's DocumentSummary and DocumentDetail."""

from __future__ import annotations

from typing import Any

from django.conf import settings

from pfm.documents.infrastructure.models import Document, DocumentDetail, DocumentLink


def extraction_status(document: Document) -> str:
    """Until extraction exists for a document it is `locked` (password) or `pending`."""
    text = getattr(document, "text", None)
    if text is not None:
        return str(text.status)
    return "locked" if document.is_locked else "pending"


def summary(
    document: Document, detail: DocumentDetail | None, link_count: int = 0
) -> dict[str, Any]:
    purge_after = None
    if document.lifecycle == "in_bin" and document.binned_at is not None:
        from datetime import timedelta

        purge_after = document.binned_at + timedelta(days=settings.BIN_RETENTION_DAYS)
    return {
        "id": str(document.id),
        "original_filename": document.original_filename,
        "media_type": document.media_type,
        "size_bytes": document.size_bytes,
        "page_count": document.page_count,
        "lifecycle": document.lifecycle,
        "doc_type": detail.doc_type if detail else None,
        "document_date": detail.document_date if detail else None,
        "issuer_name": detail.issuer_name if detail else None,
        "is_sensitive": detail.is_sensitive if detail else False,
        "is_locked": document.is_locked,
        "expires_on": detail.expires_on if detail else None,
        "renew_by": detail.renew_by if detail else None,
        "tags": list(detail.tags) if detail else [],
        "extraction_status": extraction_status(document),
        "is_latest_version": True,
        "link_count": link_count,
        "uploaded_at": document.created_at,
        "purge_after": purge_after,
    }


def link_counts(document_ids: list[Any]) -> dict[Any, int]:
    from django.db.models import Count

    rows = (
        DocumentLink.objects.filter(document_id__in=document_ids)
        .values("document_id")
        .annotate(n=Count("id"))
    )
    return {r["document_id"]: r["n"] for r in rows}

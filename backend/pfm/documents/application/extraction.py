"""Text extraction, suggestions and the search vector for one document (FR-019, FR-020).

Text layer first, local OCR for pages without one. Text is committed in batches of pages, sealed
under the document's data key, and never read by the ledger or any report: it is a search aid.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from django.db import transaction

from pfm.common.problems import NotVisible
from pfm.common.tenancy import current_tenant_id
from pfm.documents.application import indexing, keys, passwords, services
from pfm.documents.domain import sniff as kinds
from pfm.documents.domain import suggest as suggestions
from pfm.documents.infrastructure import crypto, unlockers
from pfm.documents.infrastructure.extractors import Page, UnreadableDocument, read_pages
from pfm.documents.infrastructure.models import (
    Document,
    DocumentDetail,
    DocumentSuggestion,
    DocumentText,
)
from pfm.documents.infrastructure.recognizer import RecognitionFailed, get_recognizer

BATCH_PAGES = 5
KEY_PURPOSE = "document-text"


def _aad(tenant_id: uuid.UUID, document_id: uuid.UUID) -> bytes:
    return tenant_id.bytes + b"text" + document_id.bytes


def seal_text(document: Document, text: str) -> bytes:
    data_key = keys.unwrap(bytes(document.wrapped_data_key or b""), services.KEY_PURPOSE)
    return crypto.seal(data_key, text.encode(), _aad(current_tenant_id(), document.id))


def open_text(document: Document, row: DocumentText) -> str:
    """The extracted text, decrypted. Only snippet and preview code calls this."""
    if row.sealed_text is None:
        return ""
    data_key = keys.unwrap(bytes(document.wrapped_data_key or b""), services.KEY_PURPOSE)
    plain = crypto.open_sealed(
        data_key, bytes(row.sealed_text), _aad(current_tenant_id(), document.id)
    )
    return plain.decode()


def _save(
    document: Document, row: DocumentText, texts: list[str], done: int, total: int | None
) -> None:
    detail = DocumentDetail.objects.get(document=document)
    joined = indexing.PAGE_BREAK.join(texts)
    row.sealed_text = seal_text(document, joined)
    row.pages_done, row.pages_total = done, total
    row.save()
    indexing.write_vector(document, detail, joined)


def _ocr(page: Page, languages: tuple[str, ...]) -> tuple[str, float | None, str]:
    assert page.image_png is not None
    result = get_recognizer().recognise(page.image_png, languages)
    return result.text, result.confidence, result.engine


def extract(document_id: uuid.UUID) -> DocumentText:
    """Read the document's text and index it. Safe to run again (retry, new models)."""
    document = Document.objects.filter(id=document_id, lifecycle="active").first()
    if document is None:
        raise NotVisible("No such document.")
    row: DocumentText = DocumentText.objects.get_or_create(document=document)[0]
    row.status, row.error, row.failed_pages = "pending", None, []
    row.save()
    password = passwords.password_for(document) if document.is_locked else None
    if document.is_locked and password is None:
        row.status = "locked"
        row.save()
        return row
    data = services.read(document)
    texts: list[str] = []
    failed: list[int] = []
    confidences: list[float] = []
    engine = "text-layer"
    media_type = document.media_type
    try:
        if media_type == kinds.OFFICE_ENCRYPTED and password is not None:
            data = unlockers.decrypt_office(data, password)
            media_type = kinds.sniff(data).media_type or media_type
        for index, page in enumerate(read_pages(media_type, data, password), 1):
            text = page.text
            if page.image_png is not None:
                try:
                    text, confidence, engine = _ocr(page, ("eng", "hin", "pan", "urd", "pus"))
                    if confidence is not None:
                        confidences.append(confidence)
                except RecognitionFailed:
                    failed.append(page.number)
                    text = ""
            texts.append(text)
            if index % BATCH_PAGES == 0:
                with transaction.atomic():
                    _save(document, row, texts, index, document.page_count)
    except UnreadableDocument as exc:
        row.status, row.error = "failed", str(exc)[:200]
        row.save()
        return row
    except Exception:
        row.status = "failed"
        row.error = "The text could not be read from this file."
        row.save()
        return row
    total = len(texts)
    with transaction.atomic():
        row.engine = engine
        row.failed_pages = failed
        if confidences:
            row.mean_confidence = Decimal(str(round(sum(confidences) / len(confidences), 2)))
        _save(document, row, texts, total, total)
        has_text = any(t.strip() for t in texts)
        if not has_text:
            row.status = "failed" if failed and len(failed) == total else "no_text"
        elif failed:
            row.status = "partial"
        else:
            row.status = "done"
        row.save()
        if document.page_count is None:
            Document.objects.filter(id=document.id).update(page_count=total)
        _replace_suggestions(document, "\n".join(texts))
    return row


def _replace_suggestions(document: Document, text: str) -> None:
    DocumentSuggestion.objects.filter(document=document).delete()
    DocumentSuggestion.objects.bulk_create(
        [
            DocumentSuggestion(
                tenant_id=current_tenant_id(),
                document=document,
                field=s.field,
                value=s.value,
                confidence=s.confidence,
                source=s.source,
                rules_version=s.rules_version,
            )
            for s in suggestions.suggest(document.original_filename, text)
        ]
    )


def reindex(document: Document) -> None:
    """Rebuild the vector from details and stored text (after a details change or new tables)."""
    detail = DocumentDetail.objects.get(document=document)
    row = DocumentText.objects.filter(document=document).first()
    body = open_text(document, row) if row is not None else ""
    indexing.write_vector(document, detail, body)


def document_text(document_id: uuid.UUID) -> str | None:
    """The extracted text of a document, or None while none exists (readers in other modules)."""
    document = Document.objects.filter(id=document_id).first()
    row = DocumentText.objects.filter(document_id=document_id).first()
    if document is None or row is None or row.sealed_text is None:
        return None
    return open_text(document, row)


def retry(document_id: uuid.UUID) -> None:
    """Queue a fresh extraction (the endpoint's retry)."""
    from pfm.documents.infrastructure import tasks

    DocumentText.objects.update_or_create(document_id=document_id, defaults={"status": "pending"})
    tid = current_tenant_id()
    transaction.on_commit(lambda: tasks.extract_text.delay(str(tid), str(document_id)))


def reindex_stale() -> int:
    """Rebuild every vector made with an older tokeniser or folding table (research R13)."""
    from pfm.documents.domain.tokenise import INDEX_VERSION
    from pfm.documents.infrastructure.models import DocumentSearch

    stale = DocumentSearch.objects.exclude(index_version=INDEX_VERSION).values_list(
        "document_id", flat=True
    )
    count = 0
    for document in Document.objects.filter(id__in=list(stale), lifecycle="active"):
        reindex(document)
        count += 1
    return count

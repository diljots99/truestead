"""T063: extraction per format with a fake recogniser (real Tesseract runs in CI/the worker)."""

from __future__ import annotations

import io
from typing import Any

import pytest

from pfm.audit.application.services import AuditActor
from pfm.documents.application import extraction, services
from pfm.documents.infrastructure import recognizer as rc
from pfm.documents.infrastructure.models import (
    DocumentSearch,
    DocumentSuggestion,
    DocumentText,
)

pytestmark = pytest.mark.django_db
AUDIT = AuditActor("user", "1", "api", "")


class Fake:
    engine = "fake-ocr"

    def __init__(self, text: str = "Receipt chai samosa", fail_pages: int = 0) -> None:
        self.text, self.fail, self.calls = text, fail_pages, 0

    def recognise(self, image: bytes, languages: tuple[str, ...] = rc.LANGUAGES) -> rc.Recognised:
        self.calls += 1
        if self.calls <= self.fail:
            raise rc.RecognitionFailed("nope")
        return rc.Recognised(self.text, 81.5, self.engine)


@pytest.fixture(autouse=True)
def recogniser() -> Any:
    fake = Fake()
    rc.set_recognizer(fake)
    yield fake
    rc.set_recognizer(None)


def store(f09: dict[str, bytes], name: str) -> Any:
    return services.upload(f09[name], name, AUDIT).document


def text_of(document: Any) -> str:
    return extraction.open_text(document, DocumentText.objects.get(document=document))


def test_a_text_layer_pdf_uses_the_layer_and_no_ocr(
    household: Any, f09: Any, recogniser: Fake
) -> None:
    document = store(f09, "receipt_en.pdf")
    row = extraction.extract(document.id)
    assert row.status == "done" and recogniser.calls == 0
    assert "samosa" in text_of(document) and row.pages_done == 1
    assert DocumentSuggestion.objects.filter(document=document, field="doc_type").exists()


@pytest.mark.parametrize("name", ["scan_en.pdf", "receipt_en_photo.jpg", "receipt.heic"])
def test_scans_and_photos_are_read_with_ocr(
    household: Any, f09: Any, recogniser: Fake, name: str
) -> None:
    document = store(f09, name)
    row = extraction.extract(document.id)
    assert row.status == "done" and recogniser.calls == 1
    assert row.engine == "fake-ocr" and float(row.mean_confidence or 0) == 81.5
    assert "chai" in text_of(document)


@pytest.mark.parametrize(
    "name", ["sheet.xlsx", "sheet.xls", "letter.docx", "mail.eml", "table.csv", "note.txt"]
)
def test_office_mail_and_text_files_yield_text(household: Any, f09: Any, name: str) -> None:
    document = store(f09, name)
    assert extraction.extract(document.id).status == "done"
    assert text_of(document).strip()


def test_blank_images_end_no_text_and_failed_ocr_ends_partial_or_failed(
    household: Any, f09: Any, recogniser: Fake
) -> None:
    blank = store(f09, "scan_en.pdf")
    recogniser.text = "   "
    assert extraction.extract(blank.id).status == "no_text"
    recogniser.calls, recogniser.fail, recogniser.text = 0, 1, "words"
    assert extraction.extract(blank.id).status == "failed"
    assert DocumentText.objects.get(document=blank).failed_pages == [1]


def test_a_failed_page_among_good_ones_is_partial(household: Any, f09: Any) -> None:
    import pypdfium2

    pdf = pypdfium2.PdfDocument.new()
    for _ in range(2):
        pdf.new_page(200, 200)
    buffer = io.BytesIO()
    pdf.save(buffer)
    document = services.upload(buffer.getvalue(), "two.pdf", AUDIT).document
    rc.set_recognizer(Fake("hello there friend", fail_pages=1))
    row = extraction.extract(document.id)
    assert row.status == "partial" and row.failed_pages == [1]


def test_unreadable_and_locked_files(household: Any, f09: Any) -> None:
    broken = services.upload(b"%PDF-1.7\nnot really", "x.pdf", AUDIT).document
    row = extraction.extract(broken.id)
    assert row.status == "failed" and row.error
    locked = store(f09, "locked.pdf")
    assert extraction.extract(locked.id).status == "locked"
    from pfm.documents.infrastructure.extractors import UnreadableDocument, read_pages

    with pytest.raises(UnreadableDocument):
        read_pages("application/zip", b"")


def test_a_reader_crash_ends_failed_and_is_retryable(
    household: Any, f09: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    document = store(f09, "note.txt")

    def boom(*a: Any, **k: Any) -> Any:
        raise RuntimeError("bug")

    monkeypatch.setattr(extraction, "read_pages", boom)
    assert extraction.extract(document.id).status == "failed"
    monkeypatch.undo()
    assert extraction.extract(document.id).status == "done"


def test_text_is_sealed_and_the_vector_holds_no_readable_word(household: Any, f09: Any) -> None:
    document = store(f09, "receipt_en.pdf")
    extraction.extract(document.id)
    row = DocumentText.objects.get(document=document)
    assert b"samosa" not in bytes(row.sealed_text or b"")
    vector = DocumentSearch.objects.extra(select={"v": "vector::text"}).get(document=document).v  # type: ignore[attr-defined]
    assert "samosa" not in vector and "chai" not in vector


def test_large_documents_commit_in_batches(household: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    import pypdfium2

    pdf = pypdfium2.PdfDocument.new()
    for _ in range(7):
        pdf.new_page(100, 100)
    buffer = io.BytesIO()
    pdf.save(buffer)
    document = services.upload(buffer.getvalue(), "seven.pdf", AUDIT).document
    saved: list[int] = []
    real = extraction._save
    monkeypatch.setattr(
        extraction,
        "_save",
        lambda d, r, t, done, total: (saved.append(done), real(d, r, t, done, total)),
    )
    extraction.extract(document.id)
    assert saved == [5, 7]  # a batch of five, then the rest


def test_extraction_of_a_missing_document_and_the_stale_reindex(household: Any, f09: Any) -> None:
    import uuid

    from pfm.common.problems import NotVisible

    with pytest.raises(NotVisible):
        extraction.extract(uuid.uuid4())
    document = store(f09, "note.txt")
    extraction.extract(document.id)
    DocumentSearch.objects.update(index_version=0)
    assert extraction.reindex_stale() == 1
    assert extraction.reindex_stale() == 0
    extraction.retry(document.id)
    assert DocumentText.objects.get(document=document).status == "pending"

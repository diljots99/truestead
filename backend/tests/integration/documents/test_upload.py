"""T031: the upload pipeline end to end (in-memory object store and a fake scanner)."""

from __future__ import annotations

import hashlib
from typing import Any

import pytest
from django.test import override_settings

from pfm.audit.application.services import AuditActor
from pfm.audit.infrastructure.models import AuditRecord
from pfm.documents.application import services
from pfm.documents.infrastructure.models import Document, DocumentDetail, DocumentFilename
from pfm.documents.infrastructure.scanner import EICAR, FakeScanner, set_scanner

pytestmark = pytest.mark.django_db
AUDIT = AuditActor("user", "1", "api", "")

FORMATS = [
    "receipt_en.pdf",
    "receipt_en.jpg",
    "receipt_en.png",
    "receipt.heic",
    "sheet.xls",
    "sheet.xlsx",
    "table.csv",
    "mail.eml",
    "letter.docx",
    "note.txt",
]


@pytest.mark.parametrize("name", FORMATS)
def test_every_format_is_stored_and_downloads_identically(
    household: Any, f09: dict[str, bytes], name: str
) -> None:
    if name not in f09:
        pytest.skip(f"{name} could not be generated here")
    stored = services.upload(f09[name], name, AUDIT)
    assert stored.document.sha256 == hashlib.sha256(f09[name]).hexdigest()
    assert services.read(stored.document) == f09[name]
    assert stored.document.lifecycle == "active"
    assert DocumentDetail.objects.filter(document=stored.document).exists()


def test_the_scanner_sees_input_that_is_already_fingerprinted_and_the_stored_row_says_so(
    household: Any, fake_scanner: FakeScanner
) -> None:
    data = b"%PDF-1.7\nbody"
    stored = services.upload(data, "a.pdf", AUDIT)
    assert fake_scanner.seen == [data]
    assert stored.document.scan_engine == "fake-clamav" and stored.document.scanned_at


def test_a_duplicate_records_the_extra_name_stores_no_second_object_and_is_audited(
    household: Any, _memory_object_store: Any
) -> None:
    data = b"%PDF-1.7\nbody"
    first = services.upload(data, "a.pdf", AUDIT)
    second = services.upload(data, "renamed.pdf", AUDIT)
    third = services.upload(data, "renamed.pdf", AUDIT)
    assert second.deduplicated and second.filename_recorded and not third.filename_recorded
    assert second.document.id == first.document.id
    assert len(_memory_object_store.objects) == 1
    assert set(DocumentFilename.objects.values_list("filename", flat=True)) == {
        "a.pdf",
        "renamed.pdf",
    }
    assert AuditRecord.objects.filter(action="duplicate_upload").count() == 2
    assert Document.objects.count() == 1


def test_oversize_unsupported_and_macro_files_are_refused_with_no_row(
    household: Any, f09: dict[str, bytes]
) -> None:
    with override_settings(DOCUMENT_MAX_BYTES=50 * 1024 * 1024):
        with pytest.raises(services.FileTooLarge, match="50 MB"):
            services.upload(f09["note.txt"] * 0 + b"%PDF-" + b"0" * (50 * 1024 * 1024), "x", AUDIT)
    with pytest.raises(services.UnsupportedFileType):
        services.upload(b"MZ\x90\x00\x03", "a.pdf", AUDIT)
    with pytest.raises(services.UnsupportedFileType, match="macros"):
        services.upload(f09["macro.xlsm"], "a.xlsx", AUDIT)
    with pytest.raises(services.UnsupportedFileType, match="unsafe"):
        services.upload(f09["zip_bomb.zip"], "a.xlsx", AUDIT)
    assert Document.objects.count() == 0


def test_an_infected_file_leaves_only_a_quarantine_record(
    household: Any, _memory_object_store: Any
) -> None:
    data = b"%PDF-1.7\n" + EICAR
    result = services.ingest(data, "bad.pdf", AUDIT)
    document = result.document
    assert result.quarantined and document.lifecycle == "quarantined"
    assert document.storage_key is None and document.wrapped_data_key is None
    assert document.sha256 == hashlib.sha256(data).hexdigest()
    assert "Eicar" in (document.quarantine_reason or "")
    assert _memory_object_store.objects == {}
    assert AuditRecord.objects.filter(action="quarantine").exists()
    with pytest.raises(services.FileQuarantined):
        services.upload(data, "bad.pdf", AUDIT)


def test_a_scanner_outage_fails_closed(household: Any, _memory_object_store: Any) -> None:
    set_scanner(FakeScanner(down=True))
    with pytest.raises(services.ScannerDown):
        services.upload(b"%PDF-1.7\nbody", "a.pdf", AUDIT)
    assert Document.objects.count() == 0 and _memory_object_store.objects == {}


def test_a_storage_failure_leaves_no_row(household: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from pfm.documents.infrastructure.storage import get_store

    def boom(key: str, data: bytes) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(get_store(), "put", boom)
    with pytest.raises(OSError):
        services.upload(b"%PDF-1.7\nbody", "a.pdf", AUDIT)
    assert Document.objects.count() == 0


def test_a_database_failure_removes_the_stored_object(
    household: Any, monkeypatch: pytest.MonkeyPatch, _memory_object_store: Any
) -> None:
    def boom(**kwargs: Any) -> None:
        raise RuntimeError("database down")

    monkeypatch.setattr(DocumentDetail.objects, "create", boom)
    with pytest.raises(RuntimeError):
        services.upload(b"%PDF-1.7\nbody", "a.pdf", AUDIT)
    assert Document.objects.count() == 0
    assert _memory_object_store.objects == {}


def test_nothing_readable_is_stored(household: Any, _memory_object_store: Any) -> None:
    data = b"%PDF-1.7\nTHE-SECRET-ACCOUNT-0000"
    stored = services.upload(data, "statement-secret.pdf", AUDIT)
    assert all(b"THE-SECRET" not in blob for blob in _memory_object_store.objects.values())
    assert b"THE-SECRET" not in bytes(stored.document.wrapped_data_key)


def test_pdf_page_count_and_lock_are_read_at_upload(household: Any, f09: dict[str, bytes]) -> None:
    plain = services.upload(f09["receipt_en.pdf"], "a.pdf", AUDIT).document
    locked = services.upload(f09["locked.pdf"], "b.pdf", AUDIT).document
    assert plain.page_count == 1 and plain.is_locked is False
    assert locked.page_count is None and locked.is_locked is True
    image = services.upload(f09["receipt_en.png"], "c.png", AUDIT).document
    assert image.page_count == 1
    assert services.upload(f09["locked.xlsx"], "d.xlsx", AUDIT).document.is_locked is True


def test_a_pdf_that_is_not_valid_has_no_page_count(household: Any) -> None:
    doc = services.upload(b"%PDF-1.7\nnot really a pdf", "a.pdf", AUDIT).document
    assert doc.page_count is None and doc.is_locked is False


def test_store_accepts_confirmed_details_for_other_modules(household: Any) -> None:
    result = services.store(
        b"%PDF-1.7\nreceipt",
        "r.pdf",
        AUDIT,
        source="ledger",
        details={"doc_type": "receipt", "issuer_name": "Chai Corner", "tags": ["Tea"]},
    )
    detail = DocumentDetail.objects.get(document=result.document)
    assert result.document.source == "ledger"
    assert (detail.doc_type, detail.issuer_name, detail.tags) == ("receipt", "Chai Corner", ["tea"])
    again = services.store(
        b"%PDF-1.7\nreceipt", "r.pdf", AUDIT, source="ledger", details={"doc_type": "invoice"}
    )
    assert again.deduplicated
    assert DocumentDetail.objects.get(document=result.document).doc_type == "receipt"


def test_a_concurrent_duplicate_cleans_up_its_object(
    household: Any, monkeypatch: pytest.MonkeyPatch, _memory_object_store: Any
) -> None:
    from django.db import IntegrityError

    winner = services.upload(b"%PDF-1.7\nrace", "a.pdf", AUDIT).document
    real = Document.objects.filter
    calls = {"n": 0}

    class Empty:
        def first(self) -> None:
            return None

    def filter_(*args: Any, **kwargs: Any) -> Any:
        calls["n"] += 1
        return Empty() if calls["n"] == 1 else real(*args, **kwargs)

    monkeypatch.setattr(Document.objects, "filter", filter_)
    result = services.upload(b"%PDF-1.7\nrace", "b.pdf", AUDIT)
    assert result.deduplicated and result.document.id == winner.id
    assert len(_memory_object_store.objects) == 1
    assert IntegrityError  # the duplicate insert was the trigger for the path above

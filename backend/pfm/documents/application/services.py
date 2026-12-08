"""Store and read documents (FR-001 to FR-007, research R5).

The pipeline, in order: size limit, type by content, SHA-256 of the exact bytes, duplicate check,
malware scan, envelope encryption, durable store, then one transaction for the row, details,
file name and audit record. Anything that fails leaves no row and no stray object.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from functools import partial
from typing import Any

from django.conf import settings
from django.db import IntegrityError, transaction

from pfm.audit.application.services import AuditActor
from pfm.common.clock import get_clock
from pfm.common.ids import uuid7
from pfm.common.problems import NotVisible, Problem
from pfm.common.tenancy import current_tenant_id
from pfm.documents.application import audit as vault_audit
from pfm.documents.application import indexing, keys
from pfm.documents.domain import sniff as sniffing
from pfm.documents.infrastructure import crypto
from pfm.documents.infrastructure.models import Document, DocumentDetail, DocumentFilename
from pfm.documents.infrastructure.pdfinfo import inspect_pdf
from pfm.documents.infrastructure.scanner import ScannerUnavailable, get_scanner
from pfm.documents.infrastructure.storage import get_store

__all__ = [
    "KEY_PURPOSE",
    "Document",
    "FileQuarantined",
    "FileTooLarge",
    "ScannerDown",
    "StoredDocument",
    "UnsupportedFileType",
    "get_document",
    "ingest",
    "media_types",
    "read",
    "store",
    "upload",
]

KEY_PURPOSE = "document-data-key"


class UnsupportedFileType(Problem):
    status = 415
    code = "unsupported_media_type"
    title = "That kind of file can't be stored"


class FileTooLarge(Problem):
    status = 413
    code = "file_too_large"
    title = "That file is too large"


class FileQuarantined(Problem):
    status = 422
    code = "file_quarantined"
    title = "That file was blocked as unsafe"


class ScannerDown(Problem):
    status = 503
    code = "scanner_unavailable"
    title = "Files can't be checked right now"


@dataclass(frozen=True)
class StoredDocument:
    document: Document
    deduplicated: bool
    quarantined: bool = False
    filename_recorded: bool = False


def _queue_extraction(tenant_id: uuid.UUID, document_id: uuid.UUID) -> None:
    from pfm.documents.infrastructure import tasks

    tasks.extract_text.delay(str(tenant_id), str(document_id))


def _aad(tenant_id: uuid.UUID, sha256: str) -> bytes:
    return tenant_id.bytes + sha256.encode()


def _limit_text() -> str:
    megabytes = settings.DOCUMENT_MAX_BYTES // (1024 * 1024)
    return f"{megabytes} MB" if megabytes else f"{settings.DOCUMENT_MAX_BYTES} bytes"


_REFUSALS = {
    "macro": "Files that can run macros are not accepted. Save a copy without macros and add that.",
    "archive_limits": "That file is packed in a way that looks unsafe, so it was not accepted.",
}
_UNSUPPORTED = (
    "Add a PDF, photo (JPEG, PNG, HEIC), spreadsheet (XLS, XLSX, CSV), Word (DOCX), email (EML) "
    "or text file. The file's contents, not its name, are checked."
)


def _record_name(document: Document, filename: str) -> bool:
    """Remember the name this file arrived under; True if the name is new for the document."""
    name = filename[:255]
    if not name:
        return False
    _, created = DocumentFilename.objects.get_or_create(document=document, filename=name)
    return created


def _restore_missing_bytes(document: Document, data: bytes) -> None:
    """Put a document's file back when its object is gone (a memory store lost on restart).

    The bytes hash to the stored fingerprint, so they are the ones scanned when first added.
    """
    store_ = get_store()
    assert document.storage_key is not None and document.wrapped_data_key is not None
    if store_.exists(document.storage_key):
        return
    data_key = keys.unwrap(bytes(document.wrapped_data_key), KEY_PURPOSE)
    aad = _aad(current_tenant_id(), document.sha256)
    store_.put(document.storage_key, crypto.seal(data_key, data, aad))


def _duplicate(existing: Document, filename: str, audit: AuditActor) -> StoredDocument:
    with transaction.atomic():
        recorded = _record_name(existing, filename)
        if recorded:
            from pfm.documents.application import extraction

            extraction.reindex(existing)  # the new name is searchable
        vault_audit.audit_document(
            audit,
            "duplicate_upload",
            existing,
            after={"sha256": existing.sha256},
            filename=filename,
        )
    return StoredDocument(existing, deduplicated=True, filename_recorded=recorded)


def _quarantine(
    data: bytes,
    sha256: str,
    media_type: str,
    filename: str,
    signature: str | None,
    engine: str,
    source: str,
    audit: AuditActor,
) -> StoredDocument:
    """Keep the fingerprint and the reason only: no bytes, no object, no text."""
    reason = f"Malware detected ({signature})" if signature else "Malware detected"
    with transaction.atomic():
        now = get_clock().now()
        document = Document.objects.create(
            sha256=sha256,
            media_type=media_type,
            size_bytes=len(data),
            storage_key=None,
            wrapped_data_key=None,
            original_filename=filename[:255],
            lifecycle="quarantined",
            source=source,
            scan_engine=engine,
            scanned_at=now,
            quarantine_reason=reason,
            created_by=audit.actor_id,
        )
        DocumentDetail.objects.create(document=document)
        vault_audit.audit_document(
            audit,
            "quarantine",
            document,
            after={"sha256": sha256, "reason": reason, "signature": signature or ""},
            filename=filename,
        )
    return StoredDocument(document, deduplicated=False, quarantined=True)


def ingest(
    data: bytes, filename: str, audit: AuditActor, *, source: str = "manual_upload"
) -> StoredDocument:
    """Store `data` unaltered, or say why not. An infected file returns `quarantined=True`."""
    if len(data) > settings.DOCUMENT_MAX_BYTES:
        raise FileTooLarge(f"Files can be up to {_limit_text()}.")
    sniffed = sniffing.sniff(data, filename)
    if sniffed.media_type is None:
        raise UnsupportedFileType(_REFUSALS.get(sniffed.refusal or "", _UNSUPPORTED))
    media_type = sniffed.media_type
    sha256 = hashlib.sha256(data).hexdigest()  # the fingerprint comes before anything else
    existing = Document.objects.filter(sha256=sha256, lifecycle="active").first()
    if existing is not None:
        _restore_missing_bytes(existing, data)
        return _duplicate(existing, filename, audit)
    try:
        verdict = get_scanner().scan(data)
    except ScannerUnavailable as exc:
        raise ScannerDown(
            "Files can't be checked for safety right now. Try again shortly."
        ) from exc
    if not verdict.clean:
        return _quarantine(
            data, sha256, media_type, filename, verdict.signature, verdict.engine, source, audit
        )
    tenant_id = current_tenant_id()
    document_id = uuid7()
    storage_key = f"{tenant_id}/{document_id}"
    data_key = keys.new_secret_key()
    pages: int | None = 1 if media_type in sniffing.IMAGE_TYPES else None
    locked = media_type == sniffing.OFFICE_ENCRYPTED
    if media_type == sniffing.PDF:
        pages, locked = inspect_pdf(data)
    store_ = get_store()
    store_.put(storage_key, crypto.seal(data_key, data, _aad(tenant_id, sha256)))
    try:
        with transaction.atomic():
            document = Document.objects.create(
                id=document_id,
                sha256=sha256,
                media_type=media_type,
                size_bytes=len(data),
                storage_key=storage_key,
                wrapped_data_key=keys.wrap(data_key, KEY_PURPOSE),
                original_filename=filename[:255],
                source=source,
                page_count=pages,
                is_locked=locked,
                scan_engine=verdict.engine,
                scanned_at=get_clock().now(),
                created_by=audit.actor_id,
            )
            detail = DocumentDetail.objects.create(document=document)
            _record_name(document, filename)
            indexing.write_vector(document, detail, "")
            transaction.on_commit(partial(_queue_extraction, tenant_id, document.id))
            vault_audit.audit_document(
                audit,
                "upload",
                document,
                after={
                    "sha256": sha256,
                    "media_type": media_type,
                    "size_bytes": len(data),
                    "source": source,
                },
                filename=filename,
            )
    except IntegrityError:  # a concurrent upload of the same bytes won: use its document
        store_.delete(storage_key)
        winner = Document.objects.get(sha256=sha256, lifecycle="active")
        return _duplicate(winner, filename, audit)
    except Exception:
        store_.delete(storage_key)  # best effort; the orphan sweep removes anything left
        raise
    return StoredDocument(document, deduplicated=False)


def upload(
    data: bytes, filename: str, audit: AuditActor, *, source: str = "manual_upload"
) -> StoredDocument:
    """`ingest`, but an infected file raises `FileQuarantined` (for callers without a UI)."""
    result = ingest(data, filename, audit, source=source)
    if result.quarantined:
        raise FileQuarantined(
            "That file was blocked because it looks unsafe. Nothing was kept.",
            document_id=str(result.document.id),
        )
    return result


def store(
    data: bytes,
    filename: str,
    audit: AuditActor,
    *,
    source: str,
    details: dict[str, Any] | None = None,
) -> StoredDocument:
    """The public entry point for other modules (F03 ingestion, ledger): same pipeline, no HTTP.

    `details` are optional confirmed values (doc_type, document_date, issuer_name, tags, notes).
    """
    result = upload(data, filename, audit, source=source)
    if details and not result.deduplicated:
        from pfm.documents.application import details as details_service

        details_service.set_initial(result.document, details, audit)
        if result.document.is_locked:
            from pfm.documents.application import passwords

            passwords.retry_auto_unlock(result.document, audit)
    return result


def get_document(document_id: uuid.UUID) -> Document:
    document: Document | None = Document.objects.filter(id=document_id).first()
    if document is None:
        raise NotVisible("No such document.")
    return document


def read(document: Document) -> bytes:
    """The original bytes, decrypted, exactly as uploaded."""
    tenant_id = current_tenant_id()
    assert document.storage_key is not None and document.wrapped_data_key is not None
    data_key = keys.unwrap(bytes(document.wrapped_data_key), KEY_PURPOSE)
    return crypto.open_sealed(
        data_key, get_store().get(document.storage_key), _aad(tenant_id, document.sha256)
    )


def media_types() -> tuple[str, ...]:
    return sniffing.ALLOWED

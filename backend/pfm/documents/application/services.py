"""Upload and read documents (FR-029, research R12, T085).

Files are checked by content, fingerprinted with SHA-256 before anything else, encrypted with a
per-document data key and stored. The same file uploaded twice in a household is stored once.
"""

from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass

from django.conf import settings
from django.db import IntegrityError, transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import NotVisible, Problem
from pfm.common.tenancy import current_tenant_id
from pfm.documents.application import keys
from pfm.documents.domain.sniff import ALLOWED, sniff_media_type
from pfm.documents.infrastructure import crypto
from pfm.documents.infrastructure.models import Document
from pfm.documents.infrastructure.storage import get_store

__all__ = [
    "KEY_PURPOSE",
    "Document",
    "FileTooLarge",
    "StoredDocument",
    "UnsupportedFileType",
    "get_document",
    "media_types",
    "read",
    "upload",
]

KEY_PURPOSE = "document-data-key"


class UnsupportedFileType(Problem):
    status = 415
    code = "unsupported_media_type"
    title = "That kind of file can't be attached"


class FileTooLarge(Problem):
    status = 413
    code = "file_too_large"
    title = "That file is too large"


@dataclass(frozen=True)
class StoredDocument:
    document: Document
    deduplicated: bool


def _aad(tenant_id: uuid.UUID, sha256: str) -> bytes:
    return tenant_id.bytes + sha256.encode()


@transaction.atomic
def upload(data: bytes, filename: str, audit: AuditActor) -> StoredDocument:
    """Store `data` unaltered. A repeat of the same bytes links the existing document."""
    if len(data) > settings.DOCUMENT_MAX_BYTES:
        raise FileTooLarge("Files can be up to 25 MB.")
    media_type = sniff_media_type(data[:32])
    if media_type is None:
        raise UnsupportedFileType(
            "Attach a PDF, JPEG, PNG or HEIC file. The file's contents, not its name, are checked."
        )
    sha256 = hashlib.sha256(data).hexdigest()
    existing = Document.objects.filter(sha256=sha256).first()
    if existing is not None:
        return StoredDocument(existing, deduplicated=True)
    tenant_id = current_tenant_id()
    data_key = keys.new_secret_key()
    storage_key = f"{tenant_id}/{sha256}"
    get_store().put(storage_key, crypto.seal(data_key, data, _aad(tenant_id, sha256)))
    try:
        with transaction.atomic():
            document = Document.objects.create(
                sha256=sha256,
                media_type=media_type,
                size_bytes=len(data),
                storage_key=storage_key,
                wrapped_data_key=keys.wrap(data_key, KEY_PURPOSE),
                original_filename=filename[:255],
                created_by=audit.actor_id,
            )
    except IntegrityError:  # a concurrent upload of the same bytes won: use its document
        return StoredDocument(Document.objects.get(sha256=sha256), deduplicated=True)
    record_audit(
        audit,
        "upload",
        "document",
        document.id,
        after={"sha256": sha256, "media_type": media_type, "size_bytes": len(data)},
    )
    return StoredDocument(document, deduplicated=False)


def get_document(document_id: uuid.UUID) -> Document:
    document: Document | None = Document.objects.filter(id=document_id).first()
    if document is None:
        raise NotVisible("No such document.")
    return document


def read(document: Document) -> bytes:
    """The original bytes, decrypted, exactly as uploaded."""
    tenant_id = current_tenant_id()
    data_key = keys.unwrap(bytes(document.wrapped_data_key), KEY_PURPOSE)
    plain = crypto.open_sealed(
        data_key, get_store().get(document.storage_key), _aad(tenant_id, document.sha256)
    )
    return plain


def media_types() -> tuple[str, ...]:
    return ALLOWED

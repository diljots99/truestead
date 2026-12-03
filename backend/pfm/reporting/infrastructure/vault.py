"""The vault adapter: exported files live in the document vault as fixed copies (research R9)."""

from __future__ import annotations

import uuid

from pfm.audit.application.services import AuditActor
from pfm.common.problems import NotVisible
from pfm.documents.application import services

SOURCE = "generated_report"


def store_export(data: bytes, filename: str, audit: AuditActor) -> uuid.UUID:
    stored = services.store(
        data, filename, audit, source=SOURCE, details={"doc_type": "generated_report"}
    )
    document_id: uuid.UUID = stored.document.id
    return document_id


def is_available(document_id: uuid.UUID) -> bool:
    """False once the owner has moved the file to the bin or purged it (decision Q9)."""
    try:
        document = services.get_document(document_id)
    except NotVisible:
        return False
    return bool(document.lifecycle == "active")


def read_export(document_id: uuid.UUID) -> tuple[bytes, str] | None:
    """The stored bytes and file name, or None when the file was removed."""
    if not is_available(document_id):
        return None
    document = services.get_document(document_id)
    return services.read(document), document.original_filename

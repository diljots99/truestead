"""Full export as a streamed ZIP (FR-031, research R16).

Each original is decrypted one at a time and written as it is read, into a ZIP on a
non-seekable stream, so no staging copy of the vault ever exists. The archive holds the active
originals, `index.json`, `index.csv` and `manifest.sha256`. It never holds saved passwords or
extracted text.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import uuid
import zipfile
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.core import signing
from django.db.models import Sum

from pfm.audit.application.services import AuditActor
from pfm.common.clock import get_clock
from pfm.common.problems import Problem
from pfm.common.tenancy import current_tenant_id, tenant_context
from pfm.documents.application import audit as vault_audit
from pfm.documents.application import links, services
from pfm.documents.infrastructure.models import Document, DocumentDetail
from pfm.identity.application.membership import Actor

SALT = "documents.export-token"


class BadExportToken(Problem):
    status = 401
    code = "invalid_export_token"
    title = "That export link has expired"


class _Sink(io.RawIOBase):
    """A write-only, non-seekable buffer the zip writes into; the generator drains it."""

    def __init__(self) -> None:
        self.chunks: list[bytes] = []
        self.position = 0

    def write(self, data: Any) -> int:
        blob = bytes(data)
        self.chunks.append(blob)
        self.position += len(blob)
        return len(blob)

    def tell(self) -> int:
        return self.position

    def drain(self) -> bytes:
        out, self.chunks = b"".join(self.chunks), []
        return out


def _active() -> list[Document]:
    return list(Document.objects.filter(lifecycle="active").order_by("created_at", "id"))


def request_export(actor: Actor, audit: AuditActor) -> dict[str, Any]:
    documents = _active()
    total = Document.objects.filter(lifecycle="active").aggregate(n=Sum("size_bytes"))["n"] or 0
    token = signing.dumps({"u": actor.user_id, "t": str(current_tenant_id())}, salt=SALT)
    first = documents[0] if documents else None
    if first is not None:
        vault_audit.audit_document(
            audit, "export_request", first, after={"count": len(documents), "bytes": int(total)}
        )
    return {
        "token": token,
        "expires_at": get_clock().now() + timedelta(seconds=settings.EXPORT_TOKEN_TTL_SECONDS),
        "document_count": len(documents),
        "approx_bytes": int(total),
    }


def check_token(actor: Actor, token: str) -> None:
    try:
        payload = signing.loads(token, salt=SALT, max_age=settings.EXPORT_TOKEN_TTL_SECONDS)
    except signing.BadSignature:
        raise BadExportToken("Ask for a new export.") from None
    if payload.get("u") != actor.user_id or payload.get("t") != str(current_tenant_id()):
        raise BadExportToken("Ask for a new export.")


def _safe(name: str, fallback: str) -> str:
    cleaned = re.sub(r"[^\w.\- ]", "_", name).strip(" .")
    return cleaned or fallback


def _index_row(document: Document, path: str) -> dict[str, Any]:
    detail = DocumentDetail.objects.filter(document=document).first()
    row: dict[str, Any] = {
        "file": path,
        "id": str(document.id),
        "sha256": document.sha256,
        "media_type": document.media_type,
        "size_bytes": document.size_bytes,
        "lifecycle": document.lifecycle,
        "uploaded_at": document.created_at.isoformat(),
        "extraction_status": getattr(getattr(document, "text", None), "status", "pending"),
    }
    if detail:  # pragma: no branch - every stored document has a detail row
        row.update(
            doc_type=detail.doc_type,
            document_date=detail.document_date.isoformat() if detail.document_date else None,
            issuer_name=detail.issuer_name,
            tags=list(detail.tags),
            notes=detail.notes,
            expires_on=detail.expires_on.isoformat() if detail.expires_on else None,
            renew_by=detail.renew_by.isoformat() if detail.renew_by else None,
            supersedes_id=str(detail.supersedes_id) if detail.supersedes_id else None,
            is_sensitive=detail.is_sensitive,
        )
    row["links"] = [
        {
            "target_type": link["target_type"],
            "label": link["label"],
            "locator": link["locator"],
            "is_evidence": link["is_evidence"],
        }
        for link in links.links_for_document(document.id)
    ]
    return row


def stream(actor: Actor, audit: AuditActor, token: str) -> Iterator[bytes]:
    check_token(actor, token)
    return _for_household(current_tenant_id(), _generate(audit))


def _for_household(tenant_id: uuid.UUID, chunks: Iterator[bytes]) -> Iterator[bytes]:
    """The server reads the body after the request has let go of the household, so each chunk is
    made with it active again. Entered and left per chunk: under ASGI each may run in its own
    copy of the context."""
    while True:
        with tenant_context(tenant_id):
            chunk = next(chunks, None)
        if chunk is None:
            return
        yield chunk


def _generate(audit: AuditActor) -> Iterator[bytes]:
    sink = _Sink()
    archive = zipfile.ZipFile(sink, "w", zipfile.ZIP_DEFLATED)
    manifest: list[str] = []
    index: list[dict[str, Any]] = []
    total = 0
    used: set[str] = set()
    documents = _active()
    for document in documents:
        data = services.read(document)
        base = _safe(document.original_filename, document.sha256[:12])
        path = f"documents/{str(document.id)[:8]}-{base}"
        while path in used:  # pragma: no cover - the id prefix makes this practically impossible
            path += "_"
        used.add(path)
        info = zipfile.ZipInfo(path, (document.created_at.year, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        with archive.open(info, "w", force_zip64=True) as member:
            member.write(data)
        manifest.append(f"{hashlib.sha256(data).hexdigest()}  {path}")
        index.append(_index_row(document, path))
        total += len(data)
        yield sink.drain()
    index_json = json.dumps(index, indent=2, default=str, ensure_ascii=False).encode()
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["file", "id", "sha256", "doc_type", "document_date", "issuer_name", "tags"])
    for row in index:
        writer.writerow(
            [
                row["file"],
                row["id"],
                row["sha256"],
                row.get("doc_type") or "",
                row.get("document_date") or "",
                row.get("issuer_name") or "",
                ";".join(row.get("tags", [])),
            ]
        )
    for name, body in (("index.json", index_json), ("index.csv", buffer.getvalue().encode())):
        archive.writestr(name, body)
        manifest.append(f"{hashlib.sha256(body).hexdigest()}  {name}")
    archive.writestr("manifest.sha256", ("\n".join(manifest) + "\n").encode())
    archive.close()
    if documents:
        vault_audit.audit_document(
            audit, "export_complete", documents[0], after={"count": len(documents), "bytes": total}
        )
    yield sink.drain()

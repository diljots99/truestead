"""Open, page rendering and download (FR-023 to FR-025, research R9, R11).

Every open and download is audited, members included. A sensitive document needs recent
re-authentication. A view token is bound to the user, household and document and expires after
15 minutes; it is accepted only in the `X-View-Token` header.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.core import signing

from pfm.audit.application.services import AuditActor
from pfm.common.clock import get_clock
from pfm.common.problems import Conflict, Problem
from pfm.common.tenancy import current_tenant_id
from pfm.documents.application import access, passwords, services
from pfm.documents.application import audit as vault_audit
from pfm.documents.infrastructure import renderer
from pfm.documents.infrastructure.extractors.pages import UnreadableDocument
from pfm.documents.infrastructure.models import Document, DocumentDetail
from pfm.identity.application.auth import ReauthenticationRequired
from pfm.identity.application.membership import Actor

SALT = "documents.view-token"


class DocumentLocked(Conflict):
    code = "document_locked"
    title = "This file is password protected"


class NotViewable(Problem):
    status = 415
    code = "not_viewable_in_app"
    title = "This kind of file can't be shown here"


class BadViewToken(Problem):
    status = 401
    code = "invalid_view_token"
    title = "Open the document again"


@dataclass(frozen=True)
class ViewSession:
    token: str
    page_count: int
    media_type: str
    expires_at: Any


def _needs_reauth(document: Document) -> bool:
    detail = DocumentDetail.objects.filter(document=document).first()
    return bool(detail and detail.is_sensitive)


def _gate(actor: Actor, document_id: uuid.UUID, recent_reauth: bool) -> Document:
    document = access.require_visible(actor, document_id)
    if _needs_reauth(document) and not recent_reauth:
        raise ReauthenticationRequired(
            "Re-authenticate (password, passkey or authenticator code) and try again."
        )
    return document


def issue_token(actor: Actor, document: Document) -> str:
    payload = {"u": actor.user_id, "d": str(document.id), "t": str(current_tenant_id())}
    return signing.dumps(payload, salt=SALT)


def check_token(actor: Actor, document_id: uuid.UUID, token: str) -> None:
    try:
        payload = signing.loads(token, salt=SALT, max_age=settings.VIEW_TOKEN_TTL_SECONDS)
    except signing.BadSignature:
        raise BadViewToken("Open the document again to keep reading.") from None
    ok = (
        payload.get("u") == actor.user_id
        and payload.get("d") == str(document_id)
        and payload.get("t") == str(current_tenant_id())
    )
    if not ok:
        raise BadViewToken("Open the document again to keep reading.")


def open_document(
    actor: Actor, audit: AuditActor, document_id: uuid.UUID, recent_reauth: bool
) -> ViewSession:
    document = _gate(actor, document_id, recent_reauth)
    if document.media_type not in renderer.VIEWABLE:
        raise NotViewable("Download this file to open it in another app.")
    if document.is_locked and passwords.password_for(document) is None:
        raise DocumentLocked("Enter the file's password to open it.")
    vault_audit.audit_document(audit, "open", document, filename=document.original_filename)
    return ViewSession(
        issue_token(actor, document),
        document.page_count or 1,
        document.media_type,
        get_clock().now() + timedelta(seconds=settings.VIEW_TOKEN_TTL_SECONDS),
    )


def render(actor: Actor, document_id: uuid.UUID, page: int, width: int | None, token: str) -> bytes:
    check_token(actor, document_id, token)
    document = access.require_visible(actor, document_id)
    password = passwords.password_for(document) if document.is_locked else None
    if document.is_locked and password is None:
        raise DocumentLocked("Enter the file's password to open it.")
    try:
        return renderer.render_page(
            document.media_type,
            services.read(document),
            page,
            renderer.clamp_width(width),
            password,
        )
    except renderer.PageOutOfRange:
        from pfm.common.problems import NotVisible

        raise NotVisible("No such page.") from None
    except UnreadableDocument as exc:
        raise NotViewable("This file can't be shown here. Download it instead.") from exc


def download(
    actor: Actor, audit: AuditActor, document_id: uuid.UUID, recent_reauth: bool
) -> tuple[Document, bytes]:
    document = _gate(actor, document_id, recent_reauth)
    vault_audit.audit_document(audit, "download", document, filename=document.original_filename)
    return document, services.read(document)

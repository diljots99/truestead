"""Password-protected files (FR-026 to FR-028, research R14).

A protected file is stored as received. The owner unlocks it with a password that is checked in
memory and held server-side for 30 minutes, sealed under the household key. A password is saved
only on opt-in, wrapped, scoped to issuer and type, and there is NO function here or anywhere
that returns a saved password for display: only `password_for` (used by extraction and
rendering) can use one.
"""

from __future__ import annotations

import uuid
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import get_clock
from pfm.common.problems import NotVisible, Problem
from pfm.common.tenancy import current_tenant_id
from pfm.documents.application import access, keys, services
from pfm.documents.application import audit as vault_audit
from pfm.documents.infrastructure import unlockers
from pfm.documents.infrastructure.models import Document, DocumentDetail, SavedFilePassword
from pfm.identity.application.membership import Actor

GRANT_PURPOSE = "unlock-grant"
SECRET_PURPOSE = "file-password"  # noqa: S105 - a key-wrapping purpose label, not a secret
MAX_SAVED_PER_SCOPE = 5
MAX_WRONG_PER_HOUR = 10


class WrongPassword(Problem):
    code = "wrong_password"
    title = "That password didn't open the file"


class NotLocked(Problem):
    code = "not_locked"
    title = "This file isn't password protected"


class TooManyAttempts(Problem):
    status = 429
    code = "too_many_attempts"
    title = "Too many wrong passwords"


class RememberNeedsScope(Problem):
    code = "remember_needs_issuer_and_type"
    title = "Say which issuer and document type this password is for"


class TooManySaved(Problem):
    code = "too_many_saved_passwords"
    title = "That issuer and type already has five saved passwords"


def _grant_key(document_id: uuid.UUID) -> str:
    return f"unlock:{current_tenant_id()}:{document_id}"


def _attempts_key(document_id: uuid.UUID) -> str:
    return f"unlock-wrong:{current_tenant_id()}:{document_id}"


def _store_grant(document_id: uuid.UUID, password: str) -> None:
    sealed = keys.wrap(password.encode(), GRANT_PURPOSE)
    cache.set(_grant_key(document_id), sealed, settings.UNLOCK_GRANT_TTL_SECONDS)


def _grant(document_id: uuid.UUID) -> str | None:
    sealed = cache.get(_grant_key(document_id))
    return keys.unwrap(sealed, GRANT_PURPOSE).decode() if sealed else None


def clear_grant(document_id: uuid.UUID) -> None:
    cache.delete(_grant_key(document_id))


def _saved_candidates(document: Document) -> list[SavedFilePassword]:
    detail = DocumentDetail.objects.filter(document=document).first()
    if detail is None or not detail.issuer_key or not detail.doc_type:
        return []
    return list(
        SavedFilePassword.objects.filter(
            issuer_key=detail.issuer_key, doc_type=detail.doc_type
        ).order_by("-last_success_at", "created_at")
    )


def auto_unlock(document: Document, audit: AuditActor) -> bool:
    """Try the saved passwords for this issuer and type, latest success first (FR-027)."""
    if not document.is_locked:
        return False
    candidates = _saved_candidates(document)
    if not candidates:
        return False
    data = services.read(document)
    for saved in candidates:
        secret = keys.unwrap(bytes(saved.wrapped_secret), SECRET_PURPOSE).decode()
        if unlockers.check_password(document.media_type, data, secret):
            _store_grant(document.id, secret)
            SavedFilePassword.objects.filter(id=saved.id).update(last_success_at=get_clock().now())
            vault_audit.audit_document(audit, "auto_unlock", document, after={"label": saved.label})
            return True
    vault_audit.audit_document(audit, "auto_unlock_failed", document)
    return False


def password_for(document: Document) -> str | None:
    """The password to read this locked file with (grant first, then saved ones). Internal."""
    granted = _grant(document.id)
    if granted is not None:
        return granted
    if _saved_candidates(document):
        from pfm.audit.application.services import SYSTEM

        if auto_unlock(document, SYSTEM):
            return _grant(document.id)
    return None


def _remember(document: Document, audit: AuditActor, password: str, scope: dict[str, Any]) -> None:
    from pfm.documents.application import details

    issuer = details.issuer_key(scope.get("issuer_name"))
    doc_type = scope.get("doc_type")
    label = (scope.get("label") or "").strip()
    if not issuer or not doc_type or not label:
        raise RememberNeedsScope("Choose an issuer, a document type and a label to remember it.")
    count = SavedFilePassword.objects.filter(issuer_key=issuer, doc_type=doc_type).count()
    if (
        count >= MAX_SAVED_PER_SCOPE
        and not SavedFilePassword.objects.filter(
            issuer_key=issuer, doc_type=doc_type, label=label
        ).exists()
    ):
        raise TooManySaved("Remove one of the saved passwords for it first.")
    wrapped = keys.wrap(password.encode(), SECRET_PURPOSE)
    SavedFilePassword.objects.update_or_create(
        issuer_key=issuer,
        doc_type=doc_type,
        label=label,
        defaults={
            "wrapped_secret": wrapped,
            "created_by": audit.actor_id,
            "last_success_at": get_clock().now(),
        },
    )
    record_audit(
        audit,
        "save_password",
        "document",
        document.id,
        after={"label": label, "doc_type": doc_type},
    )


def unlock(
    actor: Actor,
    audit: AuditActor,
    document_id: uuid.UUID,
    password: str,
    remember: dict[str, Any] | None = None,
) -> Document:
    document = access.require_visible(actor, document_id)
    if not document.is_locked:
        raise NotLocked("This file opens without a password.")
    wrong = cache.get(_attempts_key(document.id), 0)
    if wrong >= MAX_WRONG_PER_HOUR:
        raise TooManyAttempts("Try again in an hour, or check the password with its issuer.")
    if not unlockers.check_password(document.media_type, services.read(document), password):
        cache.set(_attempts_key(document.id), wrong + 1, 3600)
        vault_audit.audit_document(audit, "unlock_failed", document)
        raise WrongPassword("Check the password and try again.")
    with transaction.atomic():
        _store_grant(document.id, password)
        if remember:
            _remember(document, audit, password, remember)
        vault_audit.audit_document(audit, "unlock", document, after={"count": 1})
    cache.delete(_attempts_key(document.id))
    from pfm.documents.application import extraction

    extraction.retry(document.id)
    return document


def list_saved() -> list[dict[str, Any]]:
    """Scope and label only: there is deliberately nothing here that carries a password."""
    return [
        {
            "id": str(r.id),
            "issuer_name": r.issuer_key,
            "doc_type": r.doc_type,
            "label": r.label,
            "last_success_at": r.last_success_at,
            "created_at": r.created_at,
        }
        for r in SavedFilePassword.objects.order_by("issuer_key", "doc_type", "label")
    ]


def remove_saved(audit: AuditActor, password_id: uuid.UUID) -> None:
    row = SavedFilePassword.objects.filter(id=password_id).first()
    if row is None:
        raise NotVisible("No such saved password.")
    with transaction.atomic():
        record_audit(
            audit,
            "remove_password",
            "saved_file_password",
            row.id,
            before={"label": row.label, "doc_type": row.doc_type},
        )
        row.delete()


def retry_auto_unlock(document: Document, audit: AuditActor) -> None:
    """Called when issuer and type are confirmed: a locked file may now match a saved password."""
    if document.is_locked and auto_unlock(document, audit):
        from pfm.documents.application import extraction

        extraction.retry(document.id)


def try_unlock(
    document: Document, audit: AuditActor, issuer_hint: str | None, doc_type: str | None
) -> bool:
    """Open a locked document with a saved password, using the sender or file name as the issuer.

    The hint and type are recorded as the document's details when it has none, so the saved
    password lookup (issuer and type) can match (F03 R10).
    """
    from pfm.documents.application import details

    if not document.is_locked:
        return True
    if _grant(document.id) is not None:
        return True
    detail = DocumentDetail.objects.filter(document=document).first()
    values: dict[str, Any] = {}
    if issuer_hint and (detail is None or not detail.issuer_key):
        values["issuer_name"] = issuer_hint
    if doc_type and (detail is None or not detail.doc_type):
        values["doc_type"] = doc_type
    if values:
        details.set_initial(document, values, audit)
    return auto_unlock(document, audit)

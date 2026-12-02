"""Confirmed document details (FR-008 to FR-013).

Only confirmed values live here. Unknown stays null; nothing defaults to the upload date. Every
change is audited with before and after, uses optimistic versioning, and never touches the file.
"""

from __future__ import annotations

import datetime as dt
import re
import uuid
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.documents.application import access, extraction
from pfm.documents.application import audit as vault_audit
from pfm.documents.domain import versions
from pfm.documents.infrastructure.models import (
    Document,
    DocumentDetail,
    DocumentSuggestion,
    DocumentType,
)
from pfm.identity.application.membership import Actor

EDITABLE = (
    "doc_type",
    "document_date",
    "issuer_name",
    "is_sensitive",
    "expires_on",
    "renew_by",
    "tags",
    "notes",
)
MAX_TAGS, MAX_TAG, MAX_NOTES = 20, 40, 2000
_PUNCT = re.compile(r"[^\w\s]", re.UNICODE)


class InvalidDetails(Problem):
    code = "invalid_details"
    title = "Those details aren't valid"


class SupersedeCycle(Problem):
    code = "supersede_cycle"
    title = "That would make a document replace itself"


class DetailsChanged(Conflict):
    code = "version_conflict"
    title = "Someone else changed these details"


class OwnerOnly(Problem):
    status = 403
    code = "owner_only"
    title = "Only the owner can do that"


def issuer_key(name: str | None) -> str | None:
    """Casefolded, punctuation-stripped issuer name: the scope for filters and saved passwords."""
    if not name:
        return None
    key = " ".join(_PUNCT.sub(" ", name.casefold()).split())
    return key or None


def _clean_tags(tags: list[str]) -> list[str]:
    cleaned: list[str] = []
    for tag in tags:
        value = tag.strip().lower()
        if not value:
            continue
        if len(value) > MAX_TAG:
            raise InvalidDetails(f"A tag can be up to {MAX_TAG} characters.")
        if value not in cleaned:
            cleaned.append(value)
    if len(cleaned) > MAX_TAGS:
        raise InvalidDetails(f"A document can have up to {MAX_TAGS} tags.")
    return cleaned


def snapshot(detail: DocumentDetail) -> dict[str, Any]:
    return {
        "doc_type": detail.doc_type,
        "document_date": detail.document_date.isoformat() if detail.document_date else None,
        "issuer_name": detail.issuer_name,
        "is_sensitive": detail.is_sensitive,
        "expires_on": detail.expires_on.isoformat() if detail.expires_on else None,
        "renew_by": detail.renew_by.isoformat() if detail.renew_by else None,
        "tags": list(detail.tags),
        "supersedes_id": str(detail.supersedes_id) if detail.supersedes_id else None,
        "details_version": detail.details_version,
    }


def _audit_view(values: dict[str, Any], notes_changed: bool) -> dict[str, Any]:
    view = dict(values)
    if notes_changed:
        view["notes_changed"] = True
    return view


def _date(value: Any, label: str) -> dt.date | None:
    if value is None or isinstance(value, dt.date):
        return value
    try:
        return dt.date.fromisoformat(str(value))
    except ValueError:
        raise InvalidDetails(f"{label} must be a date like 2026-04-30.") from None


def _apply(detail: DocumentDetail, changes: dict[str, Any], is_owner: bool) -> None:
    unknown = set(changes) - set(EDITABLE)
    if unknown:
        raise InvalidDetails(f"These can't be set here: {', '.join(sorted(unknown))}.")
    type_default: bool | None = None
    if "doc_type" in changes:
        code = changes["doc_type"]
        if code is not None:
            row = DocumentType.objects.filter(code=code).first()
            if row is None:
                raise InvalidDetails("That isn't a known document type.")
            type_default = row.sensitive_default
        if code != detail.doc_type:
            detail.doc_type = code
            if "is_sensitive" not in changes and type_default is not None:
                detail.is_sensitive = type_default
    if "is_sensitive" in changes:
        wanted = bool(changes["is_sensitive"])
        if wanted != detail.is_sensitive:
            default = type_default
            if default is None and detail.doc_type:
                row = DocumentType.objects.filter(code=detail.doc_type).first()
                default = row.sensitive_default if row else False
            if wanted != bool(default) and not is_owner:
                raise OwnerOnly("Only the owner can change whether a document is sensitive.")
            detail.is_sensitive = wanted
    if "document_date" in changes:
        detail.document_date = _date(changes["document_date"], "The document date")
    if "expires_on" in changes:
        detail.expires_on = _date(changes["expires_on"], "The expiry date")
    if "renew_by" in changes:
        detail.renew_by = _date(changes["renew_by"], "The renewal date")
    if detail.renew_by and detail.expires_on and detail.renew_by > detail.expires_on:
        raise InvalidDetails("The renewal date can't be after the expiry date.")
    if "issuer_name" in changes:
        name = (changes["issuer_name"] or "").strip() or None
        detail.issuer_name = name
        detail.issuer_key = issuer_key(name)
    if "tags" in changes:
        detail.tags = _clean_tags(list(changes["tags"] or []))
    if "notes" in changes:
        notes = changes["notes"] or ""
        if len(notes) > MAX_NOTES:
            raise InvalidDetails(f"Notes can be up to {MAX_NOTES} characters.")
        detail.notes = notes


def _detail_for(document: Document) -> DocumentDetail:
    detail: DocumentDetail = DocumentDetail.objects.get_or_create(document=document)[0]
    return detail


_SUGGESTION_TARGET = {
    "doc_type": "doc_type",
    "document_date": "document_date",
    "issuer": "issuer_name",
    "expires_on": "expires_on",
}


def _accepted(document: Document, fields: list[str]) -> dict[str, Any]:
    """Values of the named suggestions, ready to apply as confirmed details."""
    out: dict[str, Any] = {}
    for row in DocumentSuggestion.objects.filter(document=document, field__in=fields):
        out.setdefault(_SUGGESTION_TARGET[row.field], row.value)
    return out


_UNSET: Any = object()


def _set_supersedes(actor: Actor, detail: DocumentDetail, older_id: uuid.UUID | None) -> None:
    """Mark this document as the newer version of another, or clear it (FR-012)."""
    if older_id is None:
        detail.supersedes = None
        return
    if older_id != detail.document_id:
        access.require_visible(actor, older_id)  # not found if it is not in this vault
    mapping = dict(
        DocumentDetail.objects.exclude(supersedes__isnull=True).values_list(
            "document_id", "supersedes_id"
        )
    )
    mapping[detail.document_id] = None  # this document's current link is being replaced
    if versions.would_cycle(detail.document_id, older_id, mapping):
        raise SupersedeCycle("A document can't replace itself or a newer version of itself.")
    if (
        DocumentDetail.objects.filter(supersedes_id=older_id)
        .exclude(document_id=detail.document_id)
        .exists()
    ):
        raise InvalidDetails("Another document already replaces that one.")
    detail.supersedes_id = older_id


def update_details(
    actor: Actor,
    audit: AuditActor,
    document_id: uuid.UUID,
    changes: dict[str, Any],
    *,
    expected_version: int | None = None,
    accept: list[str] | None = None,
) -> DocumentDetail:
    """Change confirmed details. The stored file is never touched.

    `accept` names suggested fields to confirm (FR-009); explicit `changes` win over them.
    """
    document = access.require_visible(actor, document_id)
    if accept:
        changes = {**_accepted(document, accept), **changes}
    with transaction.atomic():
        detail: DocumentDetail = DocumentDetail.objects.select_for_update().get(document=document)
        if expected_version is not None and expected_version != detail.details_version:
            raise DetailsChanged("These details were changed since you opened them. Reload.")
        before = snapshot(detail)
        old_notes = detail.notes
        supersede = changes.pop("supersedes_id", _UNSET) if "supersedes_id" in changes else _UNSET
        _apply(detail, changes, actor.is_owner)
        if supersede is not _UNSET:
            _set_supersedes(actor, detail, supersede)
        after = snapshot(detail)
        notes_changed = detail.notes != old_notes
        if after == before and not notes_changed:
            return detail
        detail.details_version += 1
        detail.save()
        extraction.reindex(document)
        vault_audit.audit_document(
            audit,
            "details_update",
            document,
            before=_audit_view(before, False),
            after=_audit_view(snapshot(detail), notes_changed),
        )
        if before["supersedes_id"] != snapshot(detail)["supersedes_id"]:
            vault_audit.audit_document(
                audit,
                "supersede" if detail.supersedes_id else "unsupersede",
                document,
                before={"supersedes_id": before["supersedes_id"]},
                after={"supersedes_id": snapshot(detail)["supersedes_id"]},
            )
    if document.is_locked and (before["doc_type"], before["issuer_name"]) != (
        after["doc_type"],
        after["issuer_name"],
    ):
        from pfm.documents.application import passwords

        passwords.retry_auto_unlock(document, audit)  # issuer and type may now match a password
    return detail


def set_initial(document: Document, values: dict[str, Any], audit: AuditActor) -> DocumentDetail:
    """Confirmed values supplied by the storing module (no actor: it already decided)."""
    with transaction.atomic():
        detail: DocumentDetail = _detail_for(document)
        before = snapshot(detail)
        _apply(detail, values, is_owner=True)
        detail.details_version += 1
        detail.save()
        extraction.reindex(document)
        vault_audit.audit_document(
            audit, "details_update", document, before=before, after=snapshot(detail)
        )
    return detail


def get_detail(document_id: uuid.UUID) -> DocumentDetail:
    detail: DocumentDetail | None = DocumentDetail.objects.filter(document_id=document_id).first()
    if detail is None:
        raise NotVisible("No such document.")
    return detail


def needs_details(detail: DocumentDetail) -> bool:
    """A document needs details until its type is confirmed (the "needs details" queue)."""
    return detail.doc_type is None


def types() -> list[DocumentType]:
    return list(DocumentType.objects.order_by("group", "label"))

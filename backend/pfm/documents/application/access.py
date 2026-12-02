"""Who may open which document (research R11, FR-033).

The owner sees every active document. A member sees what they uploaded and documents linked to a
record the registry says they can see. Quarantined, purged and binned documents are never
visible through these functions.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from collections.abc import Iterable
from typing import Any

from django.db.models import QuerySet

from pfm.common.problems import NotVisible
from pfm.documents.application import targets
from pfm.documents.infrastructure.models import Document, DocumentLink
from pfm.identity.application.auth import (
    ReauthenticationRequired,
    RequiresRecentReauth,
    recently_authenticated,
)
from pfm.identity.application.membership import Actor

BATCH = 200
__all__ = [
    "RequiresRecentReauth",
    "can_open",
    "require_visible",
    "visible_documents",
    "visible_ids",
]


def _visible_through_links(actor: Actor, document_ids: list[uuid.UUID]) -> set[uuid.UUID]:
    by_kind: dict[str, dict[uuid.UUID, set[uuid.UUID]]] = defaultdict(lambda: defaultdict(set))
    links = DocumentLink.objects.filter(document_id__in=document_ids, state="active").values_list(
        "document_id", "target_type", "target_id"
    )
    for document_id, kind, target_id in links:
        by_kind[kind][target_id].add(document_id)
    seen: set[uuid.UUID] = set()
    for kind, by_target in by_kind.items():
        if kind not in targets.kinds():
            continue  # an unregistered kind can prove nothing about visibility
        target = targets.get(kind)
        ids = list(by_target)
        for start in range(0, len(ids), BATCH):
            for target_id in target.visible_to(actor, ids[start : start + BATCH]):
                seen |= by_target[target_id]
    return seen


def visible_ids(actor: Actor, document_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
    """The subset of `document_ids` the actor may open (active documents only)."""
    wanted = list(document_ids)
    active = {
        row.id: row.created_by
        for row in Document.objects.filter(id__in=wanted, lifecycle="active").only(
            "id", "created_by"
        )
    }
    if actor.is_owner:
        return set(active)
    own = {i for i, creator in active.items() if creator == str(actor.user_id)}
    rest = [i for i in active if i not in own]
    return own | (_visible_through_links(actor, rest) if rest else set())


def visible_documents(actor: Actor) -> QuerySet[Document]:
    """A queryset of active documents the actor may see (members: batched through the registry)."""
    qs = Document.objects.filter(lifecycle="active")
    if actor.is_owner:
        return qs
    ids = visible_ids(actor, qs.values_list("id", flat=True))
    return qs.filter(id__in=ids)


def can_open(actor: Actor, document_id: uuid.UUID) -> bool:
    return document_id in visible_ids(actor, [document_id])


def require_visible(actor: Actor, document_id: uuid.UUID) -> Document:
    """The document, or NotVisible (404): a document you may not see is indistinguishable."""
    if not can_open(actor, document_id):
        raise NotVisible("No such document.")
    document: Document = Document.objects.get(id=document_id)
    return document


def require_recent_reauth(request: Any) -> None:
    """Sensitive operations need a recent re-authentication (FR-025, R11)."""
    if not recently_authenticated(request._request if hasattr(request, "_request") else request):
        raise ReauthenticationRequired(
            "Re-authenticate (password, passkey or authenticator code) and try again."
        )

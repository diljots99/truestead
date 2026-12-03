"""The vault link target for bills: a document links to one occurrence (FR-004b, T053)."""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from pfm.documents.application import targets
from pfm.identity.application.membership import Actor
from pfm.obligations.application import visibility
from pfm.obligations.infrastructure.models import Occurrence

KIND = "obligation_occurrence"


class OccurrenceTarget:
    kind = KIND

    def exists(self, target_id: uuid.UUID) -> bool:
        return Occurrence.objects.filter(id=target_id).exists()

    def labels(self, target_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
        rows = Occurrence.objects.filter(id__in=list(target_ids)).select_related("obligation")
        return {o.id: f"{o.obligation.payee_label}, due {o.due_date:%d %b %Y}" for o in rows}

    def visible_to(self, actor: Actor, target_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
        rows = Occurrence.objects.filter(id__in=list(target_ids)).values_list("id", "obligation_id")
        allowed = set(visibility.visible_obligations(actor).values_list("id", flat=True))
        return {i for i, ob in rows if ob in allowed}


def register_all() -> None:
    targets.register(OccurrenceTarget())

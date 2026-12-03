"""The part of categorisation other modules may use: who was paid on an entry (F05 insights)."""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass

from pfm.categorisation.infrastructure.models import EntryPayee, Payee


@dataclass(frozen=True)
class PayeeInfo:
    id: uuid.UUID
    name: str
    is_person: bool


def payees_of_entries(entry_ids: Iterable[uuid.UUID] | None = None) -> dict[uuid.UUID, PayeeInfo]:
    """Current payee per entry (entries with no payee are absent). None means every entry."""
    qs = EntryPayee.objects.filter(payee__isnull=False)
    if entry_ids is not None:
        qs = qs.filter(entry_id__in=list(entry_ids))
    latest: dict[uuid.UUID, uuid.UUID] = {}
    for row in qs.order_by("version"):
        latest[row.entry_id] = row.payee_id
    people = {p.id: p for p in Payee.objects.filter(id__in=set(latest.values()))}
    return {
        e: PayeeInfo(p, people[p].name, people[p].is_person)
        for e, p in latest.items()
        if p in people
    }


def payee_names() -> dict[uuid.UUID, str]:
    return {p.id: p.name for p in Payee.objects.all()}

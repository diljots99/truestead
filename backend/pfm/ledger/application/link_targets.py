"""The ledger's document link targets: journal entries, ledger accounts and people (research R3).

Registered at startup in `apps.py`. The vault asks them whether a record exists, what to call it,
and which of a batch of records the caller may see (the F01 per-member visibility rule).
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from pfm.documents.application import targets
from pfm.identity.application import people
from pfm.identity.application.membership import Actor
from pfm.ledger.application.visibility import get_visibility
from pfm.ledger.infrastructure.models import JournalEntry, LedgerAccount


class JournalEntryTarget:
    kind = "journal_entry"

    def exists(self, target_id: uuid.UUID) -> bool:
        return JournalEntry.objects.filter(id=target_id).exists()

    def labels(self, target_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
        rows = JournalEntry.objects.filter(id__in=list(target_ids)).values_list(
            "id", "entry_date", "description"
        )
        return {i: f"{d:%d %b %Y}: {text}" for i, d, text in rows}

    def visible_to(self, actor: Actor, target_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
        qs = JournalEntry.objects.filter(id__in=list(target_ids))
        visible = get_visibility().visible_ids(actor)
        if visible is not None:
            qs = qs.filter(lines__ledger_account_id__in=visible).distinct()
        return set(qs.values_list("id", flat=True))


class LedgerAccountTarget:
    kind = "ledger_account"

    def exists(self, target_id: uuid.UUID) -> bool:
        return LedgerAccount.objects.filter(id=target_id).exists()

    def labels(self, target_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
        rows = LedgerAccount.objects.filter(id__in=list(target_ids)).values_list("id", "name")
        return dict(rows)

    def visible_to(self, actor: Actor, target_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
        ids = set(target_ids)
        visible = get_visibility().visible_ids(actor)
        return ids if visible is None else ids & visible


class PersonTarget:
    kind = "person"

    def exists(self, target_id: uuid.UUID) -> bool:
        return any(p.id == target_id for p in people.list_people())

    def labels(self, target_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
        wanted = set(target_ids)
        return {p.id: p.display_name for p in people.list_people() if p.id in wanted}

    def visible_to(self, actor: Actor, target_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
        ids = set(target_ids)
        if actor.is_owner:
            return ids & {p.id for p in people.list_people()}
        return ids & {actor.person_id}


def register_all() -> None:
    for target in (JournalEntryTarget(), LedgerAccountTarget(), PersonTarget()):
        if target.kind not in targets.kinds():
            targets.register(target)

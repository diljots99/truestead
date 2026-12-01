"""CategoryTagService: assign or change categories on one or many lines (FR-008, FR-017).

Each change adds a tag version with an audit record; the posted entry is never touched. A request
is all or nothing. Locked-period refusal is wired in with period locking (US9, T092).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from django.db import transaction

from pfm.audit.application.services import AuditActor
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import categories
from pfm.ledger.application.entries import visible_entries
from pfm.ledger.application.visibility import can_use
from pfm.ledger.infrastructure.models import CategoryTag, JournalEntry, JournalLine

MAX_ITEMS = 500


class BulkOwnerOnly(Problem):
    status = 403
    code = "owner_only"
    title = "Only the household owner can categorise many lines at once"


@dataclass(frozen=True)
class TagItem:
    entry_id: uuid.UUID
    line_no: int
    category_id: uuid.UUID


def settled_entry_ids(entry_ids: set[uuid.UUID]) -> set[uuid.UUID]:
    """Reversals, and entries that have been reversed: their categories are fixed."""
    reversals = JournalEntry.objects.filter(id__in=entry_ids, kind=JournalEntry.Kind.REVERSAL)
    reversed_ = JournalEntry.objects.filter(reverses_entry_id__in=entry_ids)
    return set(reversals.values_list("id", flat=True)) | set(
        reversed_.values_list("reverses_entry_id", flat=True)
    )


def _check(item: TagItem, line: JournalLine | None, actor: Actor, visible: set[uuid.UUID]) -> None:
    if line is None or item.entry_id not in visible:
        raise NotVisible("No such line.")
    account = line.ledger_account
    if not can_use(actor, account.id, account.is_system):
        raise NotVisible("No such line.")


@transaction.atomic
def assign(items: list[TagItem], actor: Actor, audit_actor: AuditActor) -> list[CategoryTag]:
    if not 1 <= len(items) <= MAX_ITEMS:
        raise Problem(f"Send between 1 and {MAX_ITEMS} lines at a time.")
    if len(items) > 1 and not actor.is_owner:
        raise BulkOwnerOnly("Categorise one line at a time, or ask the owner.")
    entry_ids = {item.entry_id for item in items}
    visible = set(visible_entries(actor).filter(id__in=entry_ids).values_list("id", flat=True))
    lines = {
        (ln.entry_id, ln.line_no): ln
        for ln in JournalLine.objects.filter(entry_id__in=entry_ids).select_related(
            "ledger_account"
        )
    }
    settled = settled_entry_ids(entry_ids)
    source = CategoryTag.Source.OWNER if actor.is_owner else CategoryTag.Source.MEMBER
    tags = []
    for no, item in enumerate(items, start=1):
        line = lines.get((item.entry_id, item.line_no))
        try:
            _check(item, line, actor, visible)
            assert line is not None  # narrowed by _check
            if item.entry_id in settled:
                raise Conflict(
                    "This entry was corrected, so its category is fixed. Categorise the "
                    "replacement instead."
                )
            category = categories.get_category(item.category_id)
            tags.append(categories.tag_line(line, category, source=source, actor=audit_actor))
        except Problem as problem:
            if len(items) > 1:
                problem.detail = f"Line {no} of {len(items)}: {problem.detail} Nothing was changed."
            problem.extra["item"] = no
            raise
    return tags

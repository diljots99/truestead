"""CorrectionService: fix a posted entry by reversal plus an optional replacement (FR-007, R9).

Posted entries are never edited. A correction posts a reversal (every line flipped) and, when the
owner gives the right values, a replacement. The reversal and replacement share a correction group;
the original is found through the reversal's `reverses_entry` and the replacement's EntryLink.
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass

from django.db import IntegrityError, transaction

from pfm.audit.application.services import record_audit
from pfm.common.ids import uuid7
from pfm.common.problems import AlreadyCorrected, Conflict, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import categories, posting
from pfm.ledger.application.journal import draft_from_entry
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.application.visibility import can_use
from pfm.ledger.domain.entries import EntryDraft
from pfm.ledger.domain.templates import get_template
from pfm.ledger.infrastructure.models import (
    EntryLink,
    EntryStatus,
    JournalEntry,
    JournalLine,
)

Replacement = Callable[[PostingContext], JournalEntry]


class CannotCorrect(Problem):
    status = 403
    code = "owner_only"
    title = "Only the household owner can correct this entry"


@dataclass(frozen=True)
class CorrectionResult:
    correction_group_id: str
    original: JournalEntry
    reversal: JournalEntry
    replacement: JournalEntry | None


def check_correctable(entry: JournalEntry, actor: Actor) -> None:
    if entry.state != JournalEntry.State.POSTED:
        raise Conflict("Drafts aren't corrected: edit the draft instead.")
    if entry.kind == JournalEntry.Kind.REVERSAL:
        raise Conflict("A reversal can't be corrected. Correct the replacement entry instead.")
    if JournalEntry.objects.filter(reverses_entry=entry).exists():
        raise AlreadyCorrected("This entry has already been corrected. Refresh to see the change.")
    lines = JournalLine.objects.filter(entry=entry).select_related("ledger_account")
    if not all(can_use(actor, ln.ledger_account_id, ln.ledger_account.is_system) for ln in lines):
        raise CannotCorrect("This entry touches an account you can't see. Ask the owner.")


def _tag_reversal(original: JournalEntry, reversal: JournalEntry, ctx: PostingContext) -> None:
    """Reversal lines carry the original's categories, so category totals net to zero."""
    tags = categories.current_tags(
        list(JournalLine.objects.filter(entry=original).values_list("id", flat=True))
    )
    by_no = {
        ln.line_no: tags.get(ln.id)
        for ln in JournalLine.objects.filter(entry=original).only("id", "line_no")
    }
    for line in JournalLine.objects.filter(entry=reversal).select_related("ledger_account"):
        tag = by_no.get(line.line_no)
        if tag is not None:
            categories.tag_line(line, tag.category, source=tag.source, actor=ctx.actor)


def _post_reversal(
    original: JournalEntry, reason: str, group: uuid.UUID, ctx: PostingContext
) -> JournalEntry:
    source = draft_from_entry(original)
    draft = EntryDraft(
        original.entry_date,
        f"Reversal of: {original.description}"
        if original.description
        else "Reversal of an earlier entry",
        JournalEntry.Kind.REVERSAL,
        get_template("reversal")(lines=source.lines),
    )
    reversal_ctx = PostingContext(
        actor=ctx.actor,
        source_type=ctx.source_type,
        status=EntryStatus.Status.DERIVED,
        status_reason=f"reversal of {original.id}",
        relocate_locked=True,
    )
    try:
        with transaction.atomic():
            reversal = posting.post(
                draft,
                reversal_ctx,
                reverses_entry=original,
                correction_group_id=group,
                reason=reason,
            )
    except IntegrityError as exc:  # the unique index on reverses_entry: a concurrent correction
        raise AlreadyCorrected(
            "This entry has already been corrected. Refresh to see the change."
        ) from exc
    _tag_reversal(original, reversal, ctx)
    return reversal


@transaction.atomic
def correct(
    entry: JournalEntry,
    reason: str,
    replacement: Replacement | None,
    actor: Actor,
    ctx: PostingContext,
) -> CorrectionResult:
    """Reverse `entry` and post its replacement, all or nothing. The original row is locked."""
    if not reason.strip():
        raise Problem("Say why you are correcting this entry.")
    original: JournalEntry = JournalEntry.objects.select_for_update().get(id=entry.id)
    check_correctable(original, actor)
    group = original.correction_group_id or uuid7()
    reversal = _post_reversal(original, reason, group, ctx)
    new_entry = None
    if replacement is not None:
        new_entry = replacement(
            PostingContext(
                actor=ctx.actor,
                source_type=ctx.source_type,
                correction_group_id=group,
                relocate_locked=True,
            )
        )
        EntryLink.objects.create(
            from_entry=new_entry,
            to_entry=original,
            link_type=EntryLink.LinkType.REPLACES,
            created_by=ctx.actor.actor_id,
        )
        record_audit(
            ctx.actor,
            "create_link",
            "journal_entry",
            new_entry.id,
            after={"to_entry": str(original.id), "link_type": EntryLink.LinkType.REPLACES},
        )
    record_audit(
        ctx.actor,
        "correct" if new_entry else "reverse",
        "journal_entry",
        original.id,
        after={
            "reason": reason,
            "correction_group_id": str(group),
            "reversal_id": str(reversal.id),
            "replacement_id": str(new_entry.id) if new_entry else None,
        },
    )
    return CorrectionResult(str(group), original, reversal, new_entry)

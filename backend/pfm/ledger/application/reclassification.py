"""Reclassification: move a line's amount to an account of another type (FR-008, T055).

For example an "expense" that was really a transfer to savings. This is not a category change:
it posts a new `Derived` entry (the old account reversed, the new account charged) linked to the
original with an EntryLink. The original stays as it was.
"""

from __future__ import annotations

import uuid

from django.db import transaction

from pfm.audit.application.services import record_audit
from pfm.common.money import Money
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import categories, posting
from pfm.ledger.application.categorisation import settled_entry_ids
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.application.visibility import can_use
from pfm.ledger.domain.entries import EntryDraft, Line, Side
from pfm.ledger.domain.templates import AccountRef, get_template
from pfm.ledger.infrastructure.models import (
    EntryLink,
    EntryStatus,
    JournalEntry,
    JournalLine,
    LedgerAccount,
)


class WrongReclassification(Problem):
    code = "wrong_account"
    title = "That account can't be used here"


def _target(actor: Actor, account_id: uuid.UUID, line: JournalLine) -> LedgerAccount:
    account: LedgerAccount | None = LedgerAccount.objects.filter(id=account_id).first()
    if account is None or not can_use(actor, account.id, account.is_system):
        raise NotVisible("No such account.")
    if account.state != LedgerAccount.State.ACTIVE:
        raise WrongReclassification(f"{account.name} is closed. Choose another account.")
    if account.type == line.ledger_account.type:
        raise WrongReclassification(
            "Both accounts are the same type. To change a category, change the line's category "
            "instead."
        )
    return account


@transaction.atomic
def reclassify(
    entry: JournalEntry,
    line_no: int,
    to_account_id: uuid.UUID,
    reason: str,
    actor: Actor,
    ctx: PostingContext,
) -> JournalEntry:
    if not reason.strip():
        raise Problem("Say why you are moving this amount.")
    if entry.state != JournalEntry.State.POSTED:
        raise Conflict("Drafts aren't reclassified: edit the draft instead.")
    if entry.id in settled_entry_ids({entry.id}):
        raise Conflict("This entry was corrected. Reclassify the replacement instead.")
    row: JournalLine | None = (
        JournalLine.objects.filter(entry=entry, line_no=line_no)
        .select_related("ledger_account")
        .first()
    )
    if row is None or not can_use(actor, row.ledger_account_id, row.ledger_account.is_system):
        raise NotVisible("No such line.")
    target = _target(actor, to_account_id, row)
    source = Line(
        row.ledger_account_id,
        Side(row.side),
        Money(row.amount, row.currency),
        row.ledger_account.currency,
    )
    try:
        lines = get_template("reclassification")(
            line=source, to_account=AccountRef(target.id, target.currency, target.type)
        )
    except ValueError as exc:
        raise WrongReclassification(f"{target.name} doesn't use {row.currency}.") from exc
    draft = EntryDraft(
        entry.entry_date,
        f"Moved from {row.ledger_account.name} to {target.name}",
        JournalEntry.Kind.RECLASSIFICATION,
        lines,
    )
    derived = PostingContext(
        actor=ctx.actor,
        source_type=ctx.source_type,
        status=EntryStatus.Status.DERIVED,
        status_reason=f"reclassification of {entry.id} line {line_no}",
        relocate_locked=True,
    )
    new_entry = posting.post(draft, derived, reason=reason)
    tag = categories.current_tags([row.id]).get(row.id)
    if tag is not None:  # the old line's category reverses with it, so totals net out
        first = JournalLine.objects.select_related("ledger_account").get(entry=new_entry, line_no=1)
        categories.tag_line(first, tag.category, source=tag.source, actor=ctx.actor)
    EntryLink.objects.create(
        from_entry=new_entry,
        to_entry=entry,
        link_type=EntryLink.LinkType.RECLASSIFIES,
        created_by=ctx.actor.actor_id,
    )
    record_audit(
        ctx.actor,
        "reclassify",
        "journal_entry",
        entry.id,
        after={
            "line_no": line_no,
            "to_account": str(target.id),
            "reason": reason,
            "entry_id": str(new_entry.id),
        },
    )
    return new_entry

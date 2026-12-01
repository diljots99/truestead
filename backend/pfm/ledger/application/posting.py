"""PostingService: validate, insert entry and lines, record status and audit in one transaction."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field, replace

from django.db import DatabaseError, transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common import events
from pfm.common.clock import get_clock, household_today
from pfm.common.problems import Problem, UnbalancedEntry
from pfm.identity.application.membership import current_tenant
from pfm.ledger.application import periods
from pfm.ledger.application.events import EntriesPosted
from pfm.ledger.domain.entries import EntryDraft, LedgerRuleError
from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import EntryStatus, JournalEntry


def rule_problem(err: LedgerRuleError) -> Problem:
    problem = (
        UnbalancedEntry(str(err), **err.details)
        if err.code == "unbalanced_entry"
        else Problem(str(err), **err.details)
    )
    problem.code = err.code
    if err.code != "unbalanced_entry":
        problem.title = "The entry breaks a ledger rule"
    return problem


def db_problem(exc: DatabaseError) -> Problem:
    message = str(exc).splitlines()[0]
    code = message.split(":", 1)[0].strip() if ":" in message else "invalid_entry"
    problem = Problem(message.split(":", 1)[-1].strip())
    problem.code = (
        code
        if code in {"unbalanced_entry", "posted_immutable", "period_locked"}
        else "invalid_entry"
    )
    if problem.code == "posted_immutable":
        problem.status = 409
    return problem


@dataclass(frozen=True)
class PostingContext:
    actor: AuditActor
    source_type: str = JournalEntry.SourceType.OWNER_ENTRY
    status: str = EntryStatus.Status.INFERRED
    status_reason: str = "owner entry"
    correction_group_id: uuid.UUID | None = None  # set on a correction's replacement
    relocate_locked: bool = False  # date into the earliest open month when the month is locked
    # extra facts about where the entry came from, for example the statement it was found on
    source_ref_extra: dict[str, object] = field(default_factory=dict)


def _entry_fields(ctx: PostingContext, extra: dict[str, object]) -> dict[str, object]:
    if ctx.correction_group_id is not None:
        extra.setdefault("correction_group_id", ctx.correction_group_id)
    return extra


def validate(draft: EntryDraft) -> None:
    tenant = current_tenant()
    try:
        draft.validate(today=household_today(tenant.time_zone))
    except LedgerRuleError as err:
        raise rule_problem(err) from err


def source_ref_for(ctx: PostingContext) -> dict[str, object]:
    return {
        **ctx.source_ref_extra,
        "type": ctx.source_type,
        "by": ctx.actor.actor_id,
        "at": get_clock().now().isoformat(),
        "channel": ctx.actor.channel,
    }


@transaction.atomic
def save_draft(draft: EntryDraft, ctx: PostingContext, **extra: object) -> JournalEntry:
    """Drafts may be unbalanced; they are checked only when posted."""
    entry = repositories.insert_entry(
        draft,
        created_by=ctx.actor.actor_id,
        source_type=ctx.source_type,
        source_ref=source_ref_for(ctx),
        **_entry_fields(ctx, extra),
    )
    record_audit(
        ctx.actor,
        "create_draft",
        "journal_entry",
        entry.id,
        after={"kind": entry.kind, "date": entry.entry_date.isoformat()},
    )
    return entry


@transaction.atomic
def post_draft(entry: JournalEntry, draft: EntryDraft, ctx: PostingContext) -> JournalEntry:
    validate(draft)
    now = get_clock().now()
    try:
        with transaction.atomic():
            repositories.mark_posted(entry, posted_by=ctx.actor.actor_id, posted_at=now)
            repositories.check_constraints_now()
    except DatabaseError as exc:
        raise db_problem(exc) from exc
    repositories.add_status(
        entry, ctx.status, ctx.status_reason, recorded_by=ctx.actor.actor_id, recorded_at=now
    )
    record_audit(
        ctx.actor,
        "post",
        "journal_entry",
        entry.id,
        after={"kind": entry.kind, "date": entry.entry_date.isoformat(), "lines": len(draft.lines)},
    )
    # Subscribers (for example reconciliation) react inside this transaction: if one fails, the
    # posting is rolled back with it.
    events.publish(
        EntriesPosted(
            tenant_id=entry.tenant_id,
            entry_id=entry.id,
            kind=entry.kind,
            entry_date=entry.entry_date,
            lines=tuple((line.account_id, entry.entry_date) for line in draft.lines),
        )
    )
    return entry


@transaction.atomic
def post(draft: EntryDraft, ctx: PostingContext, **extra: object) -> JournalEntry:
    """Validate and post a new entry. Either everything is recorded or nothing is."""
    if ctx.relocate_locked:
        moved, note = periods.relocate_today(draft.entry_date)
        if note:
            draft = replace(draft, entry_date=moved)
            extra.setdefault("reference_period_note", note)
    validate(draft)
    entry = repositories.insert_entry(
        draft,
        created_by=ctx.actor.actor_id,
        source_type=ctx.source_type,
        source_ref=source_ref_for(ctx),
        **_entry_fields(ctx, extra),
    )
    return post_draft(entry, draft, ctx)

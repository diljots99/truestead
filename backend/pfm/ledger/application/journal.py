"""JournalService: manual balanced-lines entries (FR-028; created in US1 for T045, extended in US7).

An entry that fails a rule when posting is kept as an editable draft and the problem names it,
so nothing the owner typed is lost (US1 scenario 2).
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from django.db import transaction

from pfm.audit.application.services import record_audit
from pfm.common.money import Money, MoneyError
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import categories, posting
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.application.visibility import can_use
from pfm.ledger.domain.entries import EntryDraft, Line, Side
from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import CategoryTag, JournalEntry, JournalLine


@dataclass(frozen=True)
class LineInput:
    account_id: uuid.UUID
    side: str
    amount: Money
    category_id: uuid.UUID | None = None
    memo: str = ""
    counterparty_person_id: uuid.UUID | None = None
    exchange_rate: Decimal | None = None
    original_amount: Money | None = None


@dataclass(frozen=True)
class JournalRequest:
    date: dt.date
    description: str
    lines: tuple[LineInput, ...] = field(default_factory=tuple)
    reason: str = ""
    post: bool = False
    kind: str = JournalEntry.Kind.JOURNAL


ALLOWED_KINDS = (
    JournalEntry.Kind.JOURNAL,
    JournalEntry.Kind.ADJUSTMENT,
    JournalEntry.Kind.EXCHANGE,
)


def build_draft(request: JournalRequest, actor: Actor) -> EntryDraft:
    if request.kind not in ALLOWED_KINDS:
        raise Problem("A manual entry is a journal, an adjustment or a currency exchange.")
    if request.kind == JournalEntry.Kind.ADJUSTMENT and not request.reason.strip():
        raise Problem("Say why you are adjusting: an adjustment needs a reason.")
    accounts = repositories.accounts_by_id([line.account_id for line in request.lines])
    lines = []
    for no, item in enumerate(request.lines, start=1):
        account = accounts.get(item.account_id)
        if account is None or not can_use(actor, account.id, account.is_system):
            raise NotVisible(f"Line {no}: no such account.")
        if item.category_id is not None:
            categories.check_fits(categories.get_category(item.category_id), account.type)
        lines.append(
            Line(
                account_id=account.id,
                side=Side(item.side),
                amount=item.amount,
                # the Currency exchange account clears every currency (FR-039)
                account_currency=item.amount.currency
                if request.kind == JournalEntry.Kind.EXCHANGE and account.code == "SYS-FX"
                else account.currency,
                memo=item.memo,
                counterparty_person_id=item.counterparty_person_id,
                category_id=item.category_id,
                exchange_rate=item.exchange_rate,
                original_amount=item.original_amount,
            )
        )
    return EntryDraft(request.date, request.description, request.kind, tuple(lines))


def _tag_lines(entry: JournalEntry, draft: EntryDraft, actor: Actor, ctx: PostingContext) -> None:
    source = CategoryTag.Source.OWNER if actor.is_owner else CategoryTag.Source.MEMBER
    rows = (
        JournalLine.objects.filter(entry=entry).select_related("ledger_account").order_by("line_no")
    )
    for row, line in zip(rows, draft.lines, strict=True):
        if line.category_id is not None:
            categories.tag_line(
                row, categories.get_category(line.category_id), source=source, actor=ctx.actor
            )


def record(request: JournalRequest, actor: Actor, ctx: PostingContext) -> JournalEntry:
    """Save a draft, or post. A refused post keeps the draft and names it in the problem."""
    draft = build_draft(request, actor)
    with transaction.atomic():
        entry = posting.save_draft(draft, ctx, reason=request.reason)
        _tag_lines(entry, draft, actor, ctx)
    if not request.post:
        return entry
    return post_existing(entry, actor, ctx)


@transaction.atomic
def post_new(request: JournalRequest, actor: Actor, ctx: PostingContext) -> JournalEntry:
    """Post straight away, keeping no draft if refused (used for a correction's replacement)."""
    draft = build_draft(request, actor)
    entry = posting.post(draft, ctx, reason=request.reason)
    _tag_lines(entry, draft, actor, ctx)
    return entry


def draft_from_entry(entry: JournalEntry) -> EntryDraft:
    lines = tuple(
        Line(
            account_id=row.ledger_account_id,
            side=Side(row.side),
            amount=Money(row.amount, row.currency),
            account_currency=row.currency
            if entry.kind == JournalEntry.Kind.EXCHANGE and row.ledger_account.code == "SYS-FX"
            else row.ledger_account.currency,
            memo=row.memo,
            counterparty_person_id=row.counterparty_person_id,
            exchange_rate=row.exchange_rate,
        )
        for row in JournalLine.objects.filter(entry=entry)
        .select_related("ledger_account")
        .order_by("line_no")
    )
    return EntryDraft(entry.entry_date, entry.description, entry.kind, lines)


def post_existing(entry: JournalEntry, actor: Actor, ctx: PostingContext) -> JournalEntry:
    if entry.state != JournalEntry.State.DRAFT:
        raise Conflict("This entry is already posted.")
    try:
        return posting.post_draft(entry, draft_from_entry(entry), ctx)
    except Problem as problem:
        problem.extra["draft_id"] = str(entry.id)
        problem.detail = f"{problem.detail} Your entry is saved as a draft; fix it and post again."
        raise


@transaction.atomic
def update_draft(
    entry: JournalEntry, request: JournalRequest, actor: Actor, ctx: PostingContext
) -> JournalEntry:
    if entry.state != JournalEntry.State.DRAFT:
        raise Conflict(
            "Posted entries can't be edited. Correct it instead: it will be reversed and replaced."
        )
    draft = build_draft(request, actor)
    JournalEntry.objects.filter(id=entry.id).update(
        entry_date=request.date,
        description=request.description,
        reason=request.reason,
        kind=request.kind,
    )
    entry.refresh_from_db()
    repositories.replace_draft_lines(entry, draft.lines)
    _tag_lines(entry, draft, actor, ctx)
    record_audit(
        ctx.actor,
        "edit_draft",
        "journal_entry",
        entry.id,
        after={"date": request.date.isoformat(), "lines": len(draft.lines)},
    )
    return entry


@transaction.atomic
def discard(entry: JournalEntry, ctx: PostingContext) -> None:
    if entry.state != JournalEntry.State.DRAFT:
        raise Conflict(
            "Posted entries can't be deleted. Correct it instead: it will be reversed and replaced."
        )
    repositories.discard_draft(entry.id)
    record_audit(ctx.actor, "discard_draft", "journal_entry", entry.id)


def parse_money(value: str, currency: str = "INR") -> Money:
    """Money from API input (already checked to be text by the API layer)."""
    try:
        money = Money(value, currency)
    except (MoneyError, TypeError) as exc:
        raise Problem(f"{value!r} is not an amount.") from exc
    if money.amount <= Decimal(0):
        raise Problem("Amounts must be above zero.")
    return money

"""RecurringService: recurring items and their expected entries (FR-024 to FR-027, R11, T075).

Expected entries live in their own table and never touch the journal, so they cannot change a
balance or a total. Confirming one links it to an entry that was posted separately; nothing new
is posted. Changing or ending a series rewrites only the rows still `upcoming` and not yet due.
"""

from __future__ import annotations

import calendar
import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.clock import household_today
from pfm.common.money import Money
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor, all_tenant_ids, current_tenant
from pfm.ledger.application import categories
from pfm.ledger.application.visibility import can_use
from pfm.ledger.domain.schedules import Schedule, ScheduleError, occurrences
from pfm.ledger.infrastructure.models import (
    ExpectedEntry,
    JournalEntry,
    JournalLine,
    LedgerAccount,
    RecurringItem,
)

HORIZON_MONTHS = 12


class BadSchedule(Problem):
    code = "invalid_schedule"
    title = "That repeat pattern doesn't work"


@dataclass(frozen=True)
class RecurringRequest:
    name: str
    kind: str
    currency: str
    frequency: str
    start_date: dt.date
    amount: Money | None = None
    from_account_id: uuid.UUID | None = None
    to_account_id: uuid.UUID | None = None
    category_id: uuid.UUID | None = None
    interval_n: int | None = None
    anchor_day: int | None = None
    end_date: dt.date | None = None
    occurrence_limit: int | None = None


def horizon(today: dt.date) -> dt.date:
    """The last day expected entries are generated for: twelve months ahead."""
    index = today.year * 12 + (today.month - 1) + HORIZON_MONTHS
    year, month = index // 12, index % 12 + 1
    return dt.date(year, month, min(today.day, calendar.monthrange(year, month)[1]))


def schedule_of(item: RecurringItem) -> Schedule:
    return Schedule(
        item.frequency,
        item.start_date,
        item.interval_n,
        item.anchor_day,
        item.end_date,
        item.occurrence_limit,
    )


def _account(actor: Actor, account_id: uuid.UUID | None, role: str) -> LedgerAccount:
    if account_id is None:
        raise Problem(f"Choose the account the money {role}.")
    account: LedgerAccount | None = LedgerAccount.objects.filter(id=account_id).first()
    if account is None or not can_use(actor, account.id, account.is_system):
        raise NotVisible("No such account.")
    return account


def _check_accounts(request: RecurringRequest, actor: Actor) -> None:
    """Each kind needs its money account(s): income arrives in one, expense leaves one."""
    if request.kind == "expense":
        _account(actor, request.from_account_id, "leaves")
        if request.to_account_id:
            _account(actor, request.to_account_id, "is spent on")
    elif request.kind == "income":
        _account(actor, request.to_account_id, "arrives in")
        if request.from_account_id:
            _account(actor, request.from_account_id, "comes from")
    else:
        sender = _account(actor, request.from_account_id, "leaves")
        receiver = _account(actor, request.to_account_id, "arrives in")
        if sender.id == receiver.id:
            raise Problem("A transfer needs two different accounts.")
    if request.category_id is not None:
        category = categories.get_category(request.category_id)
        if request.kind == "transfer" or category.kind != request.kind:
            raise Problem("The category doesn't fit this kind of item.")


def _snapshot(item: RecurringItem) -> dict[str, Any]:
    return {
        "name": item.name,
        "kind": item.kind,
        "amount": str(item.amount) if item.amount is not None else None,
        "frequency": item.frequency,
        "interval_n": item.interval_n,
        "anchor_day": item.anchor_day,
        "start_date": item.start_date.isoformat(),
        "end_date": item.end_date.isoformat() if item.end_date else None,
        "occurrence_limit": item.occurrence_limit,
        "state": item.state,
    }


def materialise(
    item: RecurringItem, today: dt.date | None = None, *, future_only: bool = False
) -> int:
    """Create the missing expected rows up to the horizon (idempotent). Returns how many.

    A new item also creates the occurrences already due (they show as overdue until matched).
    Later top-ups and rewrites pass `future_only`, so the past is never regenerated or changed.
    """
    if item.state != RecurringItem.State.ACTIVE:
        return 0
    today = today or household_today(current_tenant().time_zone)
    try:
        dates = occurrences(schedule_of(item), horizon(today))
    except ScheduleError as exc:
        raise BadSchedule(str(exc)) from exc
    have = set(
        ExpectedEntry.objects.filter(recurring_item=item).values_list("occurrence_date", flat=True)
    )
    created = ExpectedEntry.objects.bulk_create(
        [
            ExpectedEntry(
                tenant_id=item.tenant_id,
                recurring_item=item,
                occurrence_date=d,
                expected_amount=item.amount,
            )
            for d in dates
            if d not in have and (not future_only or d >= today)
        ]
    )
    return len(created)


def _validate(request: RecurringRequest) -> None:
    if request.amount is not None:
        if not request.amount.is_positive():
            raise Problem("The amount must be above zero, or leave it empty if it varies.")
        if request.amount.currency != request.currency:
            raise Problem("The amount and the item must use the same currency.")
    try:
        Schedule(
            request.frequency,
            request.start_date,
            request.interval_n,
            request.anchor_day,
            request.end_date,
            request.occurrence_limit,
        ).validate()
    except ScheduleError as exc:
        raise BadSchedule(str(exc)) from exc


@transaction.atomic
def create(request: RecurringRequest, actor: Actor, audit: AuditActor) -> RecurringItem:
    _require_owner(actor)
    _validate(request)
    _check_accounts(request, actor)
    item: RecurringItem = RecurringItem.objects.create(
        name=request.name,
        kind=request.kind,
        amount=request.amount.amount if request.amount else None,
        currency=request.currency,
        from_account_id=request.from_account_id,
        to_account_id=request.to_account_id,
        category_id=request.category_id,
        frequency=request.frequency,
        interval_n=request.interval_n,
        anchor_day=request.anchor_day,
        start_date=request.start_date,
        end_date=request.end_date,
        occurrence_limit=request.occurrence_limit,
    )
    materialise(item)
    record_audit(audit, "create", "recurring_item", item.id, after=_snapshot(item))
    return item


def _require_owner(actor: Actor) -> None:
    if not actor.is_owner:
        raise NotVisible("Ask the household owner to manage recurring items.")


def get_item(actor: Actor, item_id: uuid.UUID) -> RecurringItem:
    _require_owner(actor)
    item: RecurringItem | None = RecurringItem.objects.filter(id=item_id).first()
    if item is None:
        raise NotVisible("No such recurring item.")
    return item


def _rewrite_future(item: RecurringItem, today: dt.date) -> None:
    """Drop upcoming rows that are not due yet, then generate them again from the new terms."""
    ExpectedEntry.objects.filter(
        recurring_item=item,
        state=ExpectedEntry.State.UPCOMING,
        occurrence_date__gte=today,
    ).delete()
    materialise(item, today, future_only=True)


@transaction.atomic
def change(
    item: RecurringItem,
    changes: dict[str, Any],
    actor: Actor,
    audit: AuditActor,
) -> RecurringItem:
    """Change future occurrences (FR-027). Past and fulfilled occurrences stay as they were."""
    _require_owner(actor)
    if item.state == RecurringItem.State.ENDED:
        raise Conflict("This series has ended. Create a new recurring item instead.")
    before = _snapshot(item)
    today = household_today(current_tenant().time_zone)
    merged: dict[str, Any] = {
        "name": item.name,
        "kind": item.kind,
        "currency": item.currency,
        "frequency": item.frequency,
        "start_date": item.start_date,
        "amount": Money(item.amount, item.currency) if item.amount is not None else None,
        "from_account_id": item.from_account_id,
        "to_account_id": item.to_account_id,
        "category_id": item.category_id,
        "interval_n": item.interval_n,
        "anchor_day": item.anchor_day,
        "end_date": item.end_date,
        "occurrence_limit": item.occurrence_limit,
    }
    merged.update(
        {k: v for k, v in changes.items() if k in merged and k not in ("kind", "currency")}
    )
    request = RecurringRequest(**merged)
    _validate(request)
    _check_accounts(request, actor)
    for field in (
        "name",
        "frequency",
        "interval_n",
        "anchor_day",
        "end_date",
        "occurrence_limit",
        "from_account_id",
        "to_account_id",
        "category_id",
    ):
        setattr(item, field, getattr(request, field))
    item.amount = request.amount.amount if request.amount else None
    item.save()
    _rewrite_future(item, today)
    record_audit(audit, "change", "recurring_item", item.id, before=before, after=_snapshot(item))
    return item


@transaction.atomic
def end(item: RecurringItem, actor: Actor, audit: AuditActor) -> RecurringItem:
    """End the series today: upcoming occurrences that are not yet due are removed."""
    _require_owner(actor)
    if item.state == RecurringItem.State.ENDED:
        return item
    before = _snapshot(item)
    today = household_today(current_tenant().time_zone)
    item.state = RecurringItem.State.ENDED
    item.end_date = min(filter(None, [item.end_date, today]))
    item.save()
    ExpectedEntry.objects.filter(
        recurring_item=item, state=ExpectedEntry.State.UPCOMING, occurrence_date__gte=today
    ).delete()
    record_audit(audit, "end", "recurring_item", item.id, before=before, after=_snapshot(item))
    return item


def list_items(actor: Actor) -> list[RecurringItem]:
    _require_owner(actor)
    return list(RecurringItem.objects.order_by("name", "id"))


def list_expected(
    actor: Actor,
    *,
    state: str | None = None,
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
) -> list[ExpectedEntry]:
    _require_owner(actor)
    today = household_today(current_tenant().time_zone)
    qs = ExpectedEntry.objects.select_related("recurring_item")
    if state == "overdue":
        qs = qs.filter(state=ExpectedEntry.State.UPCOMING, occurrence_date__lt=today)
    elif state == "upcoming":
        qs = qs.filter(state=ExpectedEntry.State.UPCOMING, occurrence_date__gte=today)
    elif state:
        qs = qs.filter(state=state)
    if date_from:
        qs = qs.filter(occurrence_date__gte=date_from)
    if date_to:
        qs = qs.filter(occurrence_date__lte=date_to)
    return list(qs.order_by("occurrence_date", "recurring_item_id"))


def display_state(expected: ExpectedEntry, today: dt.date) -> str:
    if expected.state == ExpectedEntry.State.UPCOMING and expected.occurrence_date < today:
        return "overdue"
    return str(expected.state)


def _get_expected(actor: Actor, expected_id: uuid.UUID) -> ExpectedEntry:
    _require_owner(actor)
    expected: ExpectedEntry | None = (
        ExpectedEntry.objects.select_for_update()
        .select_related("recurring_item")
        .filter(id=expected_id)
        .first()
    )
    if expected is None:
        raise NotVisible("No such expected entry.")
    return expected


def _actual_amount(item: RecurringItem, entry: JournalEntry) -> Money:
    """What the entry moved on the item's money account, or a refusal when it doesn't touch it."""
    wanted: list[tuple[uuid.UUID | None, str]] = []
    if item.kind in ("expense", "transfer"):
        wanted.append((item.from_account_id, JournalLine.Side.CREDIT))
    if item.kind in ("income", "transfer"):
        wanted.append((item.to_account_id, JournalLine.Side.DEBIT))
    for account_id, side in wanted:
        line = JournalLine.objects.filter(
            entry=entry, ledger_account_id=account_id, side=side
        ).first()
        if line is not None:
            return Money(line.amount, line.currency)
    raise Problem(f"That entry doesn't move money in or out of the account for {item.name}.")


@transaction.atomic
def confirm(
    expected_id: uuid.UUID, entry: JournalEntry, actor: Actor, audit: AuditActor
) -> ExpectedEntry:
    """Link an expected occurrence to the actual entry; the difference is shown, not posted."""
    expected = _get_expected(actor, expected_id)
    if expected.state != ExpectedEntry.State.UPCOMING:
        raise Conflict(f"This occurrence is already {expected.state}.")
    if entry.state != JournalEntry.State.POSTED:
        raise Problem("Post the entry first: an expected item is only confirmed by a recorded one.")
    if ExpectedEntry.objects.filter(fulfilled_entry=entry).exists():
        raise Conflict("That entry already confirms another expected item.")
    item = expected.recurring_item
    actual = _actual_amount(item, entry)
    expected.state = ExpectedEntry.State.FULFILLED
    expected.fulfilled_entry = entry
    expected.difference = (
        actual.amount - Decimal(expected.expected_amount)
        if expected.expected_amount is not None
        else None
    )
    expected.save()
    record_audit(
        audit,
        "confirm",
        "expected_entry",
        expected.id,
        after={
            "entry_id": str(entry.id),
            "actual": actual.as_string(),
            "difference": str(expected.difference) if expected.difference is not None else None,
        },
    )
    return expected


@transaction.atomic
def skip(expected_id: uuid.UUID, actor: Actor, audit: AuditActor) -> ExpectedEntry:
    expected = _get_expected(actor, expected_id)
    if expected.state != ExpectedEntry.State.UPCOMING:
        raise Conflict(f"This occurrence is already {expected.state}.")
    expected.state = ExpectedEntry.State.SKIPPED
    expected.save()
    record_audit(
        audit,
        "skip",
        "expected_entry",
        expected.id,
        after={"date": expected.occurrence_date.isoformat()},
    )
    return expected


def materialise_all_households() -> int:
    """The daily roll-forward: top up every household's active items (idempotent)."""
    from pfm.common.tenancy import tenant_context

    total = 0
    for tenant_id in all_tenant_ids():
        with tenant_context(tenant_id):
            for item in RecurringItem.objects.filter(state=RecurringItem.State.ACTIVE):
                total += materialise(item, future_only=True)
    return total


@transaction.atomic
def link_past_occurrences(
    item: RecurringItem, entry_ids: list[uuid.UUID], audit: AuditActor
) -> list[ExpectedEntry]:
    """Record earlier payments of a new recurring item as fulfilled occurrences (F05, R18).

    Each posted entry becomes a fulfilled expected entry on its own date; nothing is posted.
    Entries already linked to an occurrence are skipped, so a repeat call changes nothing.
    """
    linked: list[ExpectedEntry] = []
    taken = set(
        ExpectedEntry.objects.filter(fulfilled_entry_id__in=entry_ids).values_list(
            "fulfilled_entry_id", flat=True
        )
    )
    for entry in JournalEntry.objects.filter(
        id__in=entry_ids, state=JournalEntry.State.POSTED
    ).order_by("entry_date"):
        if entry.id in taken:
            continue
        actual = _actual_amount(item, entry)
        expected, _ = ExpectedEntry.objects.get_or_create(
            recurring_item=item,
            occurrence_date=entry.entry_date,
            defaults={"expected_amount": item.amount},
        )
        expected.state = ExpectedEntry.State.FULFILLED
        expected.fulfilled_entry = entry
        expected.difference = (
            actual.amount - Decimal(expected.expected_amount)
            if expected.expected_amount is not None
            else None
        )
        expected.save()
        record_audit(
            audit, "link_past", "expected_entry", expected.id, after={"entry_id": str(entry.id)}
        )
        linked.append(expected)
    return linked

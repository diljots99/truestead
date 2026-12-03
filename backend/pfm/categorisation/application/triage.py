"""Triage: decide uncategorised and suggested lines quickly (research R8, FR-008 to FR-011)."""

from __future__ import annotations

import datetime as dt
import uuid
from collections import Counter
from decimal import Decimal
from typing import Any

from django.db import transaction
from django.db.models import Case, Count, Exists, F, OuterRef, Q, QuerySet, Subquery, Sum, When

from pfm.audit.application.services import AuditActor
from pfm.categorisation.application import learning, payees
from pfm.categorisation.infrastructure.models import EntryPayee, RuleApplicationPreview, Suggestion
from pfm.common.clock import get_clock
from pfm.common.money import Money
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import categories, periods
from pfm.ledger.application.categorisation import TagItem, assign
from pfm.ledger.application.entries import visible_entries
from pfm.ledger.infrastructure.models import (
    Category,
    CategoryTag,
    JournalEntry,
    JournalLine,
    LedgerAccount,
)

BULK_CAP = 2000
CATEGORY_TYPES = (LedgerAccount.Type.INCOME, LedgerAccount.Type.EXPENSE)


def review_lines(
    *,
    payee_id: uuid.UUID | None = None,
    search: str = "",
    month: str = "",
    account_id: uuid.UUID | None = None,
) -> QuerySet[JournalLine]:
    """Category lines whose current tag is missing or Uncategorised (research R8)."""
    latest = CategoryTag.objects.filter(line=OuterRef("pk")).order_by("-version")
    reversed_ = JournalEntry.objects.filter(reverses_entry=OuterRef("entry_id"))
    qs = (
        JournalLine.objects.filter(
            ledger_account__type__in=CATEGORY_TYPES, entry__state=JournalEntry.State.POSTED
        )
        .annotate(cur_unc=Subquery(latest.values("category__is_uncategorised")[:1]))
        .annotate(has_tag=Exists(latest))
        .filter(~Exists(reversed_))
        .exclude(entry__kind=JournalEntry.Kind.REVERSAL)
    )
    qs = qs.filter(Q(has_tag=False) | Q(cur_unc=True))
    if payee_id:
        qs = qs.filter(entry_id__in=EntryPayee.objects.filter(payee_id=payee_id).values("entry_id"))
    if search:
        qs = qs.filter(entry__description__icontains=search)
    if month:
        year, mon = (int(x) for x in month.split("-"))
        qs = qs.filter(entry__entry_date__year=year, entry__entry_date__month=mon)
    if account_id:
        qs = qs.filter(entry__lines__ledger_account_id=account_id).distinct()
    return qs.select_related("entry", "ledger_account")  # type: ignore[no-any-return]


def _visible(actor: Actor, qs: QuerySet[JournalLine]) -> QuerySet[JournalLine]:
    return qs.filter(entry_id__in=visible_entries(actor).values("id"))


def summary(actor: Actor) -> dict[str, Any]:
    lines = _visible(actor, review_lines()).order_by()
    flow = Case(
        When(
            Q(side="D", ledger_account__type="expense")
            | Q(side="C", ledger_account__type="income"),
            then=F("amount"),
        ),
        default=-F("amount"),
    )
    found = lines.aggregate(count=Count("id"), total=Sum(flow))
    return {
        "count": found["count"],
        "total": Money(found["total"] or Decimal(0), "INR").as_string(),
        "suggested": Suggestion.objects.filter(state="pending")
        .values("line_id")
        .distinct()
        .count(),
    }


def _choices(payee_id: uuid.UUID | None, kind: str) -> list[dict[str, str]]:
    """Ranked choices: this payee's history first, then overall use (at most five)."""
    counter: Counter[uuid.UUID] = Counter()
    if payee_id:
        entry_ids = EntryPayee.objects.filter(payee_id=payee_id).values("entry_id")
        for tag in CategoryTag.objects.filter(
            line__entry_id__in=entry_ids, category__is_uncategorised=False
        ):
            counter[tag.category_id] += 1000
    for tag in CategoryTag.objects.filter(
        category__kind=kind, category__is_uncategorised=False
    ).order_by("-recorded_at")[:500]:
        counter[tag.category_id] += 1
    names = {c.id: c for c in Category.objects.filter(id__in=list(counter), active=True)}
    ranked = [cid for cid, _ in counter.most_common() if cid in names][:5]
    return [{"category_id": str(c), "name": names[c].name} for c in ranked]


def items(
    actor: Actor, *, sort: str = "date", limit: int = 50, offset: int = 0, **filters: Any
) -> list[dict[str, Any]]:
    qs = _visible(actor, review_lines(**filters))
    qs = qs.order_by(
        {"amount": "-amount", "date": "-entry__entry_date"}.get(sort, "-entry__entry_date"), "id"
    )
    out = []
    same_counts: dict[uuid.UUID, int] = {}
    choice_cache: dict[tuple[uuid.UUID | None, str], list[dict[str, str]]] = {}
    locked_days: dict[Any, bool] = {}
    page = list(qs.select_related("entry", "ledger_account")[offset : offset + limit])
    payee_of = payees.current_payees([ln.entry_id for ln in page])
    best: dict[uuid.UUID, Suggestion] = {}
    for found in Suggestion.objects.filter(
        line_id__in=[ln.id for ln in page], state="pending"
    ).order_by("confidence", "id"):
        best[found.line_id] = found
    for ln in page:
        payee = payee_of[ln.entry_id]
        same = 0
        if payee:
            if payee.id not in same_counts:
                same_counts[payee.id] = _visible(actor, review_lines(payee_id=payee.id)).count()
            same = same_counts[payee.id]
        sugg = best.get(ln.id)
        kind = ln.ledger_account.type
        key = (payee.id if payee else None, kind)
        if key not in choice_cache:
            choice_cache[key] = _choices(*key)
        day = ln.entry.entry_date
        if day not in locked_days:
            locked_days[day] = periods.is_locked(day)
        out.append(
            {
                "line_id": str(ln.id),
                "entry_id": str(ln.entry_id),
                "line_no": ln.line_no,
                "date": ln.entry.entry_date.isoformat(),
                "description": ln.entry.description,
                "amount": Money(ln.amount, ln.currency).as_string(),
                "side": ln.side,
                "payee": {"id": str(payee.id), "name": payee.name} if payee else None,
                "same_payee_count": same,
                "locked": locked_days[day],
                "suggestion": None
                if sugg is None
                else {
                    "id": str(sugg.id),
                    "category_id": str(sugg.category_id) if sugg.category_id else None,
                    "confidence": str(sugg.confidence),
                    "reason": sugg.reason,
                    "split_parts": sugg.split_parts,
                },
                "choices": choice_cache[key],
            }
        )
    return out


def _line(actor: Actor, line_id: uuid.UUID) -> JournalLine:
    line = (
        _visible(
            actor, JournalLine.objects.filter(id=line_id, ledger_account__type__in=CATEGORY_TYPES)
        )
        .select_related("entry", "ledger_account")
        .first()
    )
    if line is None:
        raise NotVisible("No such line.")
    return line


@transaction.atomic
def decide(
    actor: Actor,
    audit: AuditActor,
    line_id: uuid.UUID,
    *,
    action: str,
    category_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    """accept | set | skip | transfer | undo — all through the single F01 write path."""
    line = _line(actor, line_id)
    if action == "skip":
        return {"line_id": str(line_id), "result": "skipped"}
    if action == "transfer":
        return {
            "line_id": str(line_id),
            "result": "handoff",
            "handoff": f"/accounts/transfers?entry={line.entry_id}",
        }
    if action == "undo":
        return _undo(actor, audit, line)
    if action == "accept":
        sugg = (
            Suggestion.objects.filter(line_id=line_id, state="pending")
            .order_by("-confidence")
            .first()
        )
        if sugg is None:
            raise NotVisible("There is no suggestion to accept.")
        if sugg.split_parts:
            return {"line_id": str(line_id), "result": "split", "parts": sugg.split_parts}
        category_id = sugg.category_id
    if category_id is None:
        raise Problem("Pick a category.")
    Suggestion.objects.filter(line_id=line_id, state="pending", category_id=category_id).update(
        state="accepted"
    )
    assign([TagItem(line.entry_id, line.line_no, category_id)], actor, audit)
    return {"line_id": str(line_id), "result": "tagged", "category_id": str(category_id)}


def _undo(actor: Actor, audit: AuditActor, line: JournalLine) -> dict[str, Any]:
    tags = list(CategoryTag.objects.filter(line=line).order_by("-version")[:2])
    if not tags:
        raise Conflict("Nothing to undo.")
    previous = (
        tags[1].category_id
        if len(tags) > 1
        else categories.uncategorised(line.ledger_account.type).id
    )
    assign([TagItem(line.entry_id, line.line_no, previous)], actor, audit)
    return {"line_id": str(line.id), "result": "undone", "category_id": str(previous)}


# ---------------------------------------------------------------- bulk
def bulk_preview(actor: Actor, *, payee_id: uuid.UUID, category_id: uuid.UUID) -> dict[str, Any]:
    if not actor.is_owner:
        raise Problem("Only the owner can change many lines at once.")
    lines = list(_visible(actor, review_lines(payee_id=payee_id)))
    if len(lines) > BULK_CAP:
        raise Problem(f"That would change {len(lines)} lines; the limit is {BULK_CAP}.")
    open_, locked = learning.locked_split(lines)
    preview = RuleApplicationPreview.objects.create(
        kind="payee",
        payee_id=payee_id,
        category_id=category_id,
        line_ids=[str(ln.id) for ln in open_],
        line_set_hash=learning._hash([ln.id for ln in open_]),
        expires_at=get_clock().now() + dt.timedelta(minutes=learning.PREVIEW_MINUTES),
    )
    return {
        "token": str(preview.id),
        "count": len(open_),
        "locked": len(locked),
        "expires_at": preview.expires_at.isoformat(),
    }


@transaction.atomic
def bulk_apply(actor: Actor, audit: AuditActor, token: uuid.UUID) -> dict[str, Any]:
    preview = RuleApplicationPreview.objects.filter(id=token, kind="payee").first()
    if preview is None or preview.used_at is not None or preview.expires_at < get_clock().now():
        raise NotVisible("That preview is gone. Preview again.")
    current = [
        ln
        for ln in _visible(actor, review_lines(payee_id=preview.payee_id))
        if str(ln.id) in set(preview.line_ids)
    ]
    if learning._hash([ln.id for ln in current]) != preview.line_set_hash:
        raise learning.ImpactChanged("These lines changed since you looked. Preview again.")
    assert preview.category_id is not None
    done = learning.bulk_tag(current, preview.category_id, actor, audit, preview)
    return {"changed": done}

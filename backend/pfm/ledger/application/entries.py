"""Entry read model: plain-language view first, journal lines one click away (FR-005, FR-040b).

Lines on accounts the caller cannot see are redacted here as "another household account".
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from django.db.models import Exists, OuterRef, Q, QuerySet, Subquery, Sum

from pfm.common.money import Money
from pfm.common.problems import NotVisible
from pfm.documents.application import access as document_access
from pfm.documents.application import services as documents
from pfm.identity.application.membership import Actor
from pfm.ledger.application import categories, evidence
from pfm.ledger.application import links as links_module
from pfm.ledger.application.visibility import REDACTED_LABEL, get_visibility
from pfm.ledger.infrastructure.models import (
    CategoryTag,
    EntryLink,
    JournalEntry,
    JournalLine,
    LedgerAccount,
)

CATEGORY_TYPES = [LedgerAccount.Type.INCOME, LedgerAccount.Type.EXPENSE]


def visible_entries(actor: Actor) -> QuerySet[JournalEntry]:
    """Owner: everything. Member: entries touching an account they hold or answer for."""
    qs = JournalEntry.objects.all()
    visible = get_visibility().visible_ids(actor)
    if visible is not None:
        # EXISTS rather than a join plus DISTINCT: no duplicate rows, and no sort of the whole
        # table to remove them
        mine = JournalLine.objects.filter(entry=OuterRef("pk"), ledger_account_id__in=visible)
        qs = qs.filter(Exists(mine))
    return qs


def get_entry(actor: Actor, entry_id: uuid.UUID) -> JournalEntry:
    entry: JournalEntry | None = visible_entries(actor).filter(id=entry_id).first()
    if entry is None:
        raise NotVisible("No such entry.")
    return entry


def visible_document(actor: Actor, document_id: uuid.UUID) -> documents.Document:
    """A document the caller may open (the vault's rule: FR-033)."""
    return document_access.require_visible(actor, document_id)


def uncategorised_lines() -> QuerySet[JournalLine]:
    """Untagged income and expense lines, leaving out reversals and the entries they reverse."""
    tagged = CategoryTag.objects.filter(line=OuterRef("pk"))
    reversed_ = JournalEntry.objects.filter(reverses_entry=OuterRef("entry_id"))
    return (
        JournalLine.objects.filter(ledger_account__type__in=CATEGORY_TYPES)
        .filter(~Exists(tagged), ~Exists(reversed_))
        .exclude(entry__kind=JournalEntry.Kind.REVERSAL)
    )


def entry_links_many(
    entries: list[JournalEntry],
) -> dict[uuid.UUID, tuple[list[dict[str, str]], str | None]]:
    """`entry_links` for many entries: three queries however many entries there are."""
    ids = [e.id for e in entries]
    undone = EntryLink.objects.filter(unlinks_link_id=OuterRef("pk"))
    live = EntryLink.objects.filter(unlinks_link__isnull=True).filter(~Exists(undone))
    outgoing: dict[uuid.UUID, list[EntryLink]] = {}
    for link in live.filter(from_entry_id__in=ids).order_by("id"):
        outgoing.setdefault(link.from_entry_id, []).append(link)
    incoming: dict[uuid.UUID, list[EntryLink]] = {}
    for link in live.filter(to_entry_id__in=ids).order_by("id"):
        incoming.setdefault(link.to_entry_id, []).append(link)
    reversals: dict[uuid.UUID, JournalEntry] = {}
    for reversal in JournalEntry.objects.filter(reverses_entry_id__in=ids).order_by("id"):
        reversals.setdefault(reversal.reverses_entry_id, reversal)
    found: dict[uuid.UUID, tuple[list[dict[str, str]], str | None]] = {}
    for entry in entries:
        links = [
            {"to_entry_id": str(link.to_entry_id), "link_type": link.link_type}
            for link in outgoing.get(entry.id, [])
        ]
        links += [
            {"to_entry_id": str(link.from_entry_id), "link_type": f"{link.link_type}_by"}
            for link in incoming.get(entry.id, [])
        ]
        group = str(entry.correction_group_id) if entry.correction_group_id else None
        if entry.reverses_entry_id:
            links.append({"to_entry_id": str(entry.reverses_entry_id), "link_type": "reverses"})
        reversal = reversals.get(entry.id)
        if reversal is not None:
            links.append({"to_entry_id": str(reversal.id), "link_type": "reversed_by"})
            group = group or str(reversal.correction_group_id)
        found[entry.id] = (links, group)
    return found


def list_entries(
    actor: Actor,
    *,
    account_id: uuid.UUID | None = None,
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    state: str | None = None,
    uncategorised: bool = False,
    search: str | None = None,
    oldest_first: bool = False,
    category_id: uuid.UUID | None = None,
    view: str | None = None,
    amount_min: Decimal | None = None,
    amount_max: Decimal | None = None,
    sort: str | None = None,
) -> QuerySet[JournalEntry]:
    """Entries the caller can see. `view` narrows to categorised, uncategorised or transfer entries;
    `sort` is "largest" or "smallest" by the entry's amount (its debits), else by date."""
    qs = visible_entries(actor)
    if category_id is not None:
        qs = qs.filter(Exists(_lines_tagged(category_id)))
    if view == "categorised":
        qs = qs.filter(Exists(_lines_tagged(None)))
    elif view == "transfer":
        qs = qs.filter(_is_transfer())
    elif view == "uncategorised":
        uncategorised = True
    if account_id is not None:
        on_account = JournalLine.objects.filter(entry=OuterRef("pk"), ledger_account_id=account_id)
        qs = qs.filter(Exists(on_account))
    if date_from is not None:
        qs = qs.filter(entry_date__gte=date_from)
    if date_to is not None:
        qs = qs.filter(entry_date__lte=date_to)
    if state:
        qs = qs.filter(state=state)
    if uncategorised:
        qs = qs.filter(id__in=uncategorised_lines().values("entry_id"))
    if search:
        qs = qs.filter(description__icontains=search)
    if amount_min is not None or amount_max is not None or sort in {"largest", "smallest"}:
        debits = (
            JournalLine.objects.filter(entry=OuterRef("pk"), side=JournalLine.Side.DEBIT)
            .values("entry")
            .annotate(total=Sum("amount"))
            .values("total")
        )
        qs = qs.annotate(amount_total=Subquery(debits))
        if amount_min is not None:
            qs = qs.filter(amount_total__gte=amount_min)
        if amount_max is not None:
            qs = qs.filter(amount_total__lte=amount_max)
        if sort == "largest":
            return qs.order_by("-amount_total", "-entry_date", "id")
        if sort == "smallest":
            return qs.order_by("amount_total", "-entry_date", "id")
    if oldest_first:
        return qs.order_by("entry_date", "created_at", "id")
    return qs.order_by("-entry_date", "-created_at", "id")


def _is_transfer() -> Q:
    """Money moving between the household's own accounts, in any of the ways it is recorded: an
    entry of kind transfer, one side of a live transfer link (statement-imported pairs are two
    entries), or an entry whose lines are all on asset and liability accounts (a cash withdrawal
    reclassified into a wallet, a move through the transit account). Opening balances and anything
    touching income, expense or equity are not transfers. To be used with filter()."""
    undone = EntryLink.objects.filter(unlinks_link_id=OuterRef("pk"))
    live = EntryLink.objects.filter(
        link_type=EntryLink.LinkType.TRANSFER_COUNTERPART, unlinks_link__isnull=True
    ).filter(~Exists(undone))
    outside_own = JournalLine.objects.filter(entry=OuterRef("pk")).exclude(
        ledger_account__type__in=[LedgerAccount.Type.ASSET, LedgerAccount.Type.LIABILITY]
    )
    return (
        Q(kind=JournalEntry.Kind.TRANSFER)
        | Exists(live.filter(from_entry=OuterRef("pk")))
        | Exists(live.filter(to_entry=OuterRef("pk")))
        | (~Exists(outside_own) & Exists(JournalLine.objects.filter(entry=OuterRef("pk"))))
    )


def _lines_tagged(category_id: uuid.UUID | None) -> QuerySet[JournalLine]:
    """Income or expense lines of the entry in hand whose latest tag is `category_id` (any when
    None). To be used inside Exists()."""
    latest = (
        CategoryTag.objects.filter(line=OuterRef("pk"))
        .order_by("-version")
        .values("category_id")[:1]
    )
    lines: QuerySet[JournalLine] = JournalLine.objects.filter(
        entry=OuterRef("pk"), ledger_account__type__in=CATEGORY_TYPES
    ).annotate(current_category=Subquery(latest))
    if category_id is None:
        return lines.filter(current_category__isnull=False)  # type: ignore[misc]
    return lines.filter(current_category=category_id)  # type: ignore[misc]


def _money(amount: Any, currency: str) -> dict[str, str]:
    return {"amount": Money(amount, currency).as_string(), "currency": currency}


def plain_summary(entry: JournalEntry, lines: list[dict[str, Any]]) -> str:
    """'Paid ₹450.00 for Groceries from HDFC Savings' style summary (FR-005)."""
    by_side = {
        "D": [ln for ln in lines if ln["side"] == "D"],
        "C": [ln for ln in lines if ln["side"] == "C"],
    }
    if entry.kind == "expense" and by_side["D"] and by_side["C"]:
        spend, source = by_side["D"][0], by_side["C"][0]
        category = spend["category"]["name"] if spend["category"] else "Uncategorised"
        amount = Money(spend["amount"]["amount"], spend["amount"]["currency"]).display()
        return f"Paid {amount} for {category} from {source['account_label']}"
    if entry.kind == "income" and by_side["D"] and by_side["C"]:
        into, earned = by_side["D"][0], by_side["C"][0]
        category = earned["category"]["name"] if earned["category"] else "Uncategorised"
        amount = Money(into["amount"]["amount"], into["amount"]["currency"]).display()
        return f"Received {amount} into {into['account_label']} for {category}"
    if entry.kind == "split" and lines:
        total = max(lines, key=lambda ln: Decimal(ln["amount"]["amount"]))
        parts = len(lines) - 1
        verb = "Received" if total["side"] == "D" else "Paid"
        direction = "into" if total["side"] == "D" else "from"
        amount = Money(total["amount"]["amount"], total["amount"]["currency"]).display()
        return f"{verb} {amount} {direction} {total['account_label']}, split in {parts} parts"
    if entry.kind == "transfer" and by_side["D"] and by_side["C"]:
        moved = Money(by_side["D"][0]["amount"]["amount"], by_side["D"][0]["amount"]["currency"])
        return (
            f"Moved {moved.display()} from {by_side['C'][0]['account_label']} "
            f"to {by_side['D'][0]['account_label']}"
        )
    return entry.description


def entry_view(entry: JournalEntry, actor: Actor) -> dict[str, Any]:
    return entry_views([entry], actor)[0]


def entry_views(entries: list[JournalEntry], actor: Actor) -> list[dict[str, Any]]:
    """`entry_view` for many entries. Everything the views need is read for the whole page at
    once (lines, tags, links, status, notes, attachments), so a page of 200 costs the same
    handful of queries as a page of 1."""
    if not entries:
        return []
    ids = [e.id for e in entries]
    visible = get_visibility().visible_ids(actor)
    rows_by_entry: dict[uuid.UUID, list[JournalLine]] = {}
    for row in (
        JournalLine.objects.filter(entry_id__in=ids)
        .select_related("ledger_account")
        .order_by("line_no")
    ):
        rows_by_entry.setdefault(row.entry_id, []).append(row)
    tags = categories.current_tags([row.id for rows in rows_by_entry.values() for row in rows])
    fallbacks: dict[str, Any] = {}
    parts = _Parts(
        links=entry_links_many(entries),
        histories=evidence.status_histories(ids),
        notes=evidence.current_notes(ids),
        attachments=evidence.attachments_for_entries(ids),
        awaiting=links_module.awaiting_counterparts(entries),
    )
    views = []
    for entry in entries:
        lines = []
        for row in rows_by_entry.get(entry.id, []):
            account = row.ledger_account
            shown = visible is None or account.id in visible or account.is_system
            tag = tags.get(row.id)
            if tag is not None:
                category: dict[str, Any] | None = {
                    "id": str(tag.category_id),
                    "name": tag.category.name,
                    "tag_version": tag.version,
                }
            elif account.type in CATEGORY_TYPES:
                if account.type not in fallbacks:
                    fallbacks[account.type] = categories.uncategorised(account.type)
                fallback = fallbacks[account.type]
                category = {"id": str(fallback.id), "name": fallback.name, "tag_version": 0}
            else:
                category = None
            lines.append(
                {
                    "line_no": row.line_no,
                    "account_id": str(account.id) if shown else None,
                    "account_label": account.name if shown else REDACTED_LABEL,
                    "side": row.side,
                    "amount": _money(row.amount, row.currency),
                    "original_amount": _money(row.original_amount, row.original_currency)
                    if row.original_amount
                    else None,
                    "category": category if shown else None,
                    "counterparty_person_id": str(row.counterparty_person_id)
                    if row.counterparty_person_id
                    else None,
                }
            )
        views.append(_entry_json(entry, lines, parts))
    return views


@dataclass(frozen=True)
class _Parts:
    """What `entry_views` reads once for the page, keyed by entry id."""

    links: dict[uuid.UUID, tuple[list[dict[str, str]], str | None]]
    histories: dict[uuid.UUID, list[dict[str, str]]]
    notes: dict[uuid.UUID, str]
    attachments: dict[uuid.UUID, list[dict[str, object]]]
    awaiting: set[uuid.UUID]


def _entry_json(entry: JournalEntry, lines: list[dict[str, Any]], parts: _Parts) -> dict[str, Any]:
    summary_lines = [
        {
            **ln,
            "category": ln["category"]
            if ln["category"] and ln["category"]["tag_version"]
            else None,
        }
        for ln in lines
    ]
    links, group = parts.links[entry.id]
    history = parts.histories.get(entry.id, [])
    return {
        "id": str(entry.id),
        "state": entry.state,
        "kind": entry.kind,
        "date": entry.entry_date.isoformat(),
        "description": entry.description,
        "plain_summary": plain_summary(entry, summary_lines),
        "lines": lines,
        "status": history[-1]["status"] if history else None,
        "status_history": history,
        "source": entry.source_ref,
        "reverses_entry_id": str(entry.reverses_entry_id) if entry.reverses_entry_id else None,
        "correction_group_id": group,
        "reference_period_note": entry.reference_period_note or None,
        "links": links,
        "awaiting_counterpart": entry.id in parts.awaiting,
        "note": parts.notes.get(entry.id),
        "attachments": parts.attachments.get(entry.id, []),
        "posted_at": entry.posted_at.isoformat() if entry.posted_at else None,
    }

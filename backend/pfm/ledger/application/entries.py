"""Entry read model: plain-language view first, journal lines one click away (FR-005, FR-040b).

Lines on accounts the caller cannot see are redacted here as "another household account".
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db.models import Exists, OuterRef, QuerySet

from pfm.common.money import Money
from pfm.common.problems import NotVisible
from pfm.documents.application import services as documents
from pfm.identity.application.membership import Actor
from pfm.ledger.application import categories, evidence
from pfm.ledger.application import links as links_module
from pfm.ledger.application.visibility import REDACTED_LABEL, get_visibility
from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import (
    CategoryTag,
    EntryAttachment,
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
        qs = qs.filter(lines__ledger_account_id__in=visible).distinct()
    return qs


def get_entry(actor: Actor, entry_id: uuid.UUID) -> JournalEntry:
    entry: JournalEntry | None = visible_entries(actor).filter(id=entry_id).first()
    if entry is None:
        raise NotVisible("No such entry.")
    return entry


def visible_document(actor: Actor, document_id: uuid.UUID) -> documents.Document:
    """A document the caller may download: it is attached to an entry they can see."""
    attached = EntryAttachment.objects.filter(document_id=document_id).values_list(
        "entry_id", flat=True
    )
    if not visible_entries(actor).filter(id__in=list(attached)).exists():
        raise NotVisible("No such document.")
    return documents.get_document(document_id)


def uncategorised_lines() -> QuerySet[JournalLine]:
    """Untagged income and expense lines, leaving out reversals and the entries they reverse."""
    tagged = CategoryTag.objects.filter(line=OuterRef("pk"))
    reversed_ = JournalEntry.objects.filter(reverses_entry=OuterRef("entry_id"))
    return (
        JournalLine.objects.filter(ledger_account__type__in=CATEGORY_TYPES)
        .filter(~Exists(tagged), ~Exists(reversed_))
        .exclude(entry__kind=JournalEntry.Kind.REVERSAL)
    )


def entry_links(entry: JournalEntry) -> tuple[list[dict[str, str]], str | None]:
    """Links in both directions, plus reversal links, and the correction group (FR-007)."""
    undone = EntryLink.objects.filter(unlinks_link_id=OuterRef("pk"))
    live = EntryLink.objects.filter(unlinks_link__isnull=True).filter(~Exists(undone))
    links = [
        {"to_entry_id": str(link.to_entry_id), "link_type": link.link_type}
        for link in live.filter(from_entry=entry)
    ]
    links += [
        {"to_entry_id": str(link.from_entry_id), "link_type": f"{link.link_type}_by"}
        for link in live.filter(to_entry=entry)
    ]
    group = str(entry.correction_group_id) if entry.correction_group_id else None
    if entry.reverses_entry_id:
        links.append({"to_entry_id": str(entry.reverses_entry_id), "link_type": "reverses"})
    reversal = JournalEntry.objects.filter(reverses_entry=entry).first()
    if reversal is not None:
        links.append({"to_entry_id": str(reversal.id), "link_type": "reversed_by"})
        group = group or str(reversal.correction_group_id)
    return links, group


def list_entries(
    actor: Actor,
    *,
    account_id: uuid.UUID | None = None,
    date_from: dt.date | None = None,
    date_to: dt.date | None = None,
    state: str | None = None,
    uncategorised: bool = False,
) -> QuerySet[JournalEntry]:
    qs = visible_entries(actor)
    if account_id is not None:
        qs = qs.filter(lines__ledger_account_id=account_id)
    if date_from is not None:
        qs = qs.filter(entry_date__gte=date_from)
    if date_to is not None:
        qs = qs.filter(entry_date__lte=date_to)
    if state:
        qs = qs.filter(state=state)
    if uncategorised:
        qs = qs.filter(id__in=uncategorised_lines().values("entry_id"))
    return qs.distinct().order_by("-entry_date", "-created_at")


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
    visible = get_visibility().visible_ids(actor)
    rows = list(
        JournalLine.objects.filter(entry=entry).select_related("ledger_account").order_by("line_no")
    )
    tags = categories.current_tags([row.id for row in rows])
    lines = []
    for row in rows:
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
            fallback = categories.uncategorised(account.type)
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
    summary_lines = [
        {
            **ln,
            "category": ln["category"]
            if ln["category"] and ln["category"]["tag_version"]
            else None,
        }
        for ln in lines
    ]
    links, group = entry_links(entry)
    return {
        "id": str(entry.id),
        "state": entry.state,
        "kind": entry.kind,
        "date": entry.entry_date.isoformat(),
        "description": entry.description,
        "plain_summary": plain_summary(entry, summary_lines),
        "lines": lines,
        "status": repositories.current_status(entry.id),
        "status_history": evidence.status_history(entry.id),
        "source": entry.source_ref,
        "reverses_entry_id": str(entry.reverses_entry_id) if entry.reverses_entry_id else None,
        "correction_group_id": group,
        "reference_period_note": entry.reference_period_note or None,
        "links": links,
        "awaiting_counterpart": links_module.awaiting_counterpart(entry),
        "note": evidence.current_note(entry.id),
        "attachments": evidence.attachments_for(entry),
        "posted_at": entry.posted_at.isoformat() if entry.posted_at else None,
    }

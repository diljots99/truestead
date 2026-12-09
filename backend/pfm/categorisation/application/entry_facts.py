"""What the ledger and statement say about entries, read for many at once (spec 024)."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

from django.db.models import Sum

from pfm.ingestion.infrastructure.models import ExtractedLine
from pfm.ledger.infrastructure.models import JournalEntry, JournalLine


@dataclass(frozen=True)
class EntryInfo:
    entry_id: uuid.UUID
    date: dt.date
    narration: str
    total: Decimal
    currency: str
    direction: str | None  # "out" | "in" | None when the statement did not say


def entry_info(entry_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, EntryInfo]:
    """Date, narration, total and direction for entries: three queries however many."""
    ids = list(entry_ids)
    if not ids:
        return {}
    totals = {
        row["entry_id"]: (row["total"], row["currency"])
        for row in JournalLine.objects.filter(entry_id__in=ids, side="D")
        .values("entry_id", "currency")
        .annotate(total=Sum("amount"))
    }
    directions = {
        entry_id: ("out" if direction == "debit" else "in")
        for entry_id, direction in ExtractedLine.objects.filter(
            entry_id__in=ids, import_obj__state="posted"
        )
        .exclude(dup_status__in=["matched_manual", "matched_alert"])
        .values_list("entry_id", "direction")
    }
    out: dict[uuid.UUID, EntryInfo] = {}
    for entry in JournalEntry.objects.filter(id__in=ids):
        total, currency = totals.get(entry.id, (Decimal("0"), "INR"))
        out[entry.id] = EntryInfo(
            entry.id, entry.entry_date, entry.description, total, currency, directions.get(entry.id)
        )
    return out

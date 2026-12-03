"""Parsed facts per posted entry, for categorisation (F04) and other readers of the ledger.

`line_facts(entry_ids)` answers "what did the statement say about this entry": the original
narration, the reference, and the UPI parts (payee, VPA, RRN, bank) where the narration carried
them. Nothing is guessed: a missing part is absent (FR-025).
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass

from pfm.ingestion.infrastructure.models import ExtractedLine


@dataclass(frozen=True)
class LineFacts:
    entry_id: uuid.UUID
    narration: str
    reference: str | None
    payee: str | None
    vpa: str | None
    rrn: str | None
    bank: str | None
    upi_status: str


def line_facts(entry_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, LineFacts]:
    rows = ExtractedLine.objects.filter(
        entry_id__in=list(entry_ids), import_obj__state="posted"
    ).exclude(dup_status__in=["matched_manual", "matched_alert"])
    out: dict[uuid.UUID, LineFacts] = {}
    for row in rows:
        parts = row.upi or {}
        assert row.entry_id is not None
        out[row.entry_id] = LineFacts(
            row.entry_id,
            row.narration,
            row.reference,
            parts.get("payee"),
            parts.get("vpa"),
            parts.get("rrn"),
            parts.get("bank"),
            row.upi_status,
        )
    return out

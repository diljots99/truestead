"""LineFactsProvider port (research R2, Q1): what the engine knows about a posted line."""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

_VPA = re.compile(r"[\w.\-]{2,}@[A-Za-z]{2,}")


@dataclass(frozen=True)
class EntryFacts:
    entry_id: uuid.UUID
    narration: str
    payee: str | None = None
    vpa: str | None = None
    upi: bool = False


class LineFactsProvider(Protocol):
    def facts(self, entry_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, EntryFacts]: ...


class IngestionFacts:
    """Uses the statement ingestion's parsed UPI parts (F03/004 `line_facts`), with a fallback.

    Where ingestion has nothing for an entry (a hand-typed one), the entry description is the
    narration and a VPA pattern in it supplies the UPI ID (Q1 fallback).
    """

    def facts(self, entry_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, EntryFacts]:
        from pfm.ingestion.application.facts import line_facts
        from pfm.ledger.infrastructure.models import JournalEntry

        ids = list(entry_ids)
        parsed = line_facts(ids)
        out: dict[uuid.UUID, EntryFacts] = {}
        for entry in JournalEntry.objects.filter(id__in=ids):
            got = parsed.get(entry.id)
            if got is not None:
                out[entry.id] = EntryFacts(
                    entry.id,
                    got.narration or entry.description,
                    got.payee,
                    got.vpa,
                    got.upi_status == "parsed",
                )
                continue
            match = _VPA.search(entry.description)
            out[entry.id] = EntryFacts(
                entry.id, entry.description, None, match.group(0) if match else None, bool(match)
            )
        return out


_provider: LineFactsProvider = IngestionFacts()


def get_provider() -> LineFactsProvider:
    return _provider


def set_provider(provider: LineFactsProvider | None) -> None:
    global _provider
    _provider = provider or IngestionFacts()

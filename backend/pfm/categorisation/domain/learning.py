"""Learning from a correction: evaluate a payee's history and propose a rule (research R7)."""

from __future__ import annotations

import itertools
import uuid
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal

MAJORITY = Decimal("0.6")


@dataclass(frozen=True)
class HistoryItem:
    category_id: uuid.UUID
    amount: Decimal


@dataclass(frozen=True)
class Proposal:
    category_id: uuid.UUID
    conflict_flag: bool
    amount_min: Decimal | None = None
    amount_max: Decimal | None = None
    reason: str = ""


def propose(
    corrected: uuid.UUID, corrected_amount: Decimal, history: list[HistoryItem]
) -> tuple[Proposal | None, list[Proposal]]:
    """The proposal (or None) and alternatives. `history` is the payee's earlier tagged lines."""
    items = [*history, HistoryItem(corrected, corrected_amount)]
    counts = Counter(i.category_id for i in items)
    if len(counts) == 1:
        return Proposal(corrected, False, reason="Every earlier payment went to this category."), []
    alternatives: list[Proposal] = []
    bands = _bands(items)
    if bands is not None:
        mine = bands[corrected]
        alternatives.append(
            Proposal(corrected, False, mine[0], mine[1], "Amounts for this category differ.")
        )
    top, top_count = counts.most_common(1)[0]
    if Decimal(top_count) / Decimal(len(items)) >= MAJORITY:
        alternatives.append(
            Proposal(top, True, reason="Most earlier payments went here, but not all.")
        )
        return None, alternatives
    return None, alternatives


def _bands(items: list[HistoryItem]) -> dict[uuid.UUID, tuple[Decimal, Decimal]] | None:
    by: dict[uuid.UUID, list[Decimal]] = {}
    for i in items:
        by.setdefault(i.category_id, []).append(i.amount)
    bands = {c: (min(v), max(v)) for c, v in by.items()}
    ordered = sorted(bands.values())
    for a, b in itertools.pairwise(ordered):
        if a[1] >= b[0]:
            return None
    return bands

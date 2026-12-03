"""One-to-one matching of statement lines to existing manual or alert entries (FR-016, R11).

Exact amount and direction are required; the date may differ by up to three days. An entry is
assigned to at most one line. A tie for the best candidate is `ambiguous`, never guessed.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

WINDOW_DAYS = 3


@dataclass(frozen=True)
class MatchLine:
    key: int  # the line ordinal
    date: dt.date | None
    amount: Decimal
    direction: str
    reference: str | None = None


@dataclass(frozen=True)
class Candidate:
    entry_id: str
    date: dt.date
    amount: Decimal
    direction: str
    kind: str  # manual | alert
    reference: str | None = None


@dataclass(frozen=True)
class Assignment:
    key: int
    entry_id: str
    kind: str
    score: int
    reasons: tuple[str, ...]


def score(line: MatchLine, cand: Candidate) -> tuple[int, tuple[str, ...]] | None:
    if line.date is None or line.amount != cand.amount or line.direction != cand.direction:
        return None
    gap = abs((line.date - cand.date).days)
    if gap > WINDOW_DAYS:
        return None
    reasons = ["same_amount", "same_date" if gap == 0 else "date_within_3_days"]
    value = 100 - 10 * gap
    if line.reference and cand.reference and line.reference == cand.reference:
        value += 30
        reasons.append("same_reference")
    return value, tuple(reasons)


def assign(
    lines: Sequence[MatchLine], candidates: Sequence[Candidate]
) -> tuple[list[Assignment], set[int]]:
    """(assignments, ambiguous line keys). No entry is assigned twice."""
    pairs: list[tuple[int, int, str, MatchLine, Candidate, tuple[str, ...]]] = []
    for line in lines:
        for cand in candidates:
            scored = score(line, cand)
            if scored:
                pairs.append((-scored[0], line.key, cand.entry_id, line, cand, scored[1]))
    pairs.sort(key=lambda p: (p[0], p[1], p[2]))
    taken_lines: set[int] = set()
    taken_entries: set[str] = set()
    ambiguous: set[int] = set()
    best: dict[int, int] = {}
    for neg, key, _entry_id, *_ in pairs:
        if key not in best:
            best[key] = neg
        elif best[key] == neg and key not in taken_lines:
            ambiguous.add(key)
    out: list[Assignment] = []
    for neg, key, entry_id, _line, cand, reasons in pairs:
        if key in taken_lines or entry_id in taken_entries or key in ambiguous:
            continue
        taken_lines.add(key)
        taken_entries.add(entry_id)
        out.append(Assignment(key, entry_id, cand.kind, -neg, reasons))
    return out, ambiguous

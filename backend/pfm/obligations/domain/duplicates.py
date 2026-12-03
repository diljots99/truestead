"""Duplicate scoring between obligations (FR-002). Pure: callers pass plain facts."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

THRESHOLD = Decimal("0.6")
_WORDS = re.compile(r"[a-z0-9]+")


@dataclass(frozen=True)
class Facts:
    kind: str
    payee: str
    amount: Decimal | None
    linked: tuple[str, str] | None
    watched_sender: str | None
    consumer_index: bytes | None


def tokens(text: str) -> set[str]:
    return set(_WORDS.findall(text.lower()))


def similarity(a: str, b: str) -> Decimal:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return Decimal(0)
    return Decimal(len(ta & tb)) / Decimal(len(ta | tb))


def score(a: Facts, b: Facts) -> tuple[Decimal, list[str]]:
    total = Decimal(0)
    reasons: list[str] = []
    if a.consumer_index and a.consumer_index == b.consumer_index:
        total += Decimal("0.5")
        reasons.append("Same consumer number")
    if a.linked and a.linked == b.linked:
        total += Decimal("0.5")
        reasons.append("Linked to the same record")
    if a.watched_sender and a.watched_sender.lower() == (b.watched_sender or "").lower():
        total += Decimal("0.4")
        reasons.append("Same sender of bill emails")
    sim = similarity(a.payee, b.payee)
    if sim >= Decimal("0.6"):
        total += Decimal("0.3")
        reasons.append("Similar payee name")
    if a.kind == b.kind:
        total += Decimal("0.1")
        reasons.append("Same kind")
    if a.amount is not None and a.amount == b.amount:
        total += Decimal("0.1")
        reasons.append("Same amount")
    return min(total, Decimal(1)), reasons


def is_probable(total: Decimal) -> bool:
    return total >= THRESHOLD

"""Weakest component and the completeness label (FR-016, FR-017)."""

from __future__ import annotations

from decimal import Decimal

from pfm.health.domain.scoring import round_half_up
from pfm.health.domain.types import Key, Total


def weakest(total: Total) -> Key | None:
    """The known component that gives up the most: lowest score, ties broken by key order."""
    known = [s for s in total.components if s.status == "known" and s.score is not None]
    if not known:
        return None
    return min(known, key=lambda s: (s.score or Decimal(0), s.key.value)).key


def completeness_label(total: Total) -> str | None:
    if total.status == "complete":
        return None
    pct = round_half_up(total.known_weight, 0)
    if total.status == "partial":
        return f"Partial — {pct}% of weight known"
    return f"No score — only {pct}% of weight known"

"""Responsibility share sets (data-model.md PropertyShareSet): effective-dated, sum to 100."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from pfm.common.allocation import allocate_fairly
from pfm.common.money import Money

HUNDRED = Decimal(100)


class ShareError(ValueError):
    pass


@dataclass(frozen=True)
class Share:
    person_id: UUID
    percent: Decimal


@dataclass(frozen=True)
class ShareSet:
    effective_from: date
    shares: tuple[Share, ...]


def validate_shares(shares: Sequence[Share]) -> tuple[Share, ...]:
    if not shares:
        raise ShareError("At least one share is required")
    ids = [s.person_id for s in shares]
    if len(set(ids)) != len(ids):
        raise ShareError("A person can appear only once in a share set")
    if any(s.percent <= 0 for s in shares):
        raise ShareError("Every share must be above zero")
    if sum((s.percent for s in shares), Decimal(0)) != HUNDRED:
        raise ShareError("Shares must add up to exactly 100")
    return tuple(shares)


def in_force(sets: Sequence[ShareSet], on: date) -> ShareSet | None:
    """The set with the latest effective date on or before `on`; None when none applies."""
    candidates = [s for s in sets if s.effective_from <= on]
    return max(candidates, key=lambda s: s.effective_from) if candidates else None


def split(total: Money, shares: Sequence[Share]) -> dict[UUID, Money]:
    """Per-person figures that sum to the whole to the paisa (largest remainder)."""
    validate_shares(shares)
    parts = allocate_fairly(total, [s.percent for s in shares]).parts
    return {s.person_id: p for s, p in zip(shares, parts, strict=True)}

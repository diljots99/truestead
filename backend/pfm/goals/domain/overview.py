"""The all-goals overview (research R10, FR-019): totals stated as facts, no recommendation."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from pfm.goals.domain.types import ZERO


@dataclass(frozen=True)
class Row:
    goal_id: uuid.UUID
    priority: int
    required_monthly: Decimal | None  # None when not computable
    excluded_reason: str | None = None  # overdue, no_target_date, not_projectable, achieved
    remaining: Decimal | None = None


@dataclass(frozen=True)
class Overview:
    required_total: Decimal
    included: tuple[uuid.UUID, ...]
    excluded: tuple[tuple[uuid.UUID, str], ...]
    average_savings: Decimal | None
    disposable_income: Decimal | None
    gap_vs_savings: Decimal | None  # required - savings; positive is a shortfall
    gap_vs_income: Decimal | None


def build(
    rows: Sequence[Row], average_savings: Decimal | None, disposable_income: Decimal | None
) -> Overview:
    ordered = sorted(rows, key=lambda r: r.priority)
    total = ZERO
    included: list[uuid.UUID] = []
    excluded: list[tuple[uuid.UUID, str]] = []
    for row in ordered:
        if row.excluded_reason is not None:
            excluded.append((row.goal_id, row.excluded_reason))
        elif row.required_monthly is None:
            excluded.append((row.goal_id, "not_projectable"))
        else:
            total += row.required_monthly
            included.append(row.goal_id)
    return Overview(
        total,
        tuple(included),
        tuple(excluded),
        average_savings,
        disposable_income,
        None if average_savings is None else total - average_savings,
        None if disposable_income is None else total - disposable_income,
    )


def reorder(
    current_ranks: dict[uuid.UUID, int], new_order: Sequence[uuid.UUID]
) -> dict[uuid.UUID, int]:
    """Redistribute the ranks the given goals occupy among them, in the new order (OQ-10)."""
    slots = sorted(current_ranks[g] for g in new_order)
    return dict(zip(new_order, slots, strict=True))

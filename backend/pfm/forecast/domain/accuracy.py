"""Accuracy statistics and miss causes (research R11)."""

from __future__ import annotations

import datetime as dt
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from pfm.forecast.domain.model import ZERO, Projected

MIN_MEASURED = 8
RATIO = Decimal("0.000001")


@dataclass(frozen=True)
class Measure:
    error: Decimal
    error_pct: Decimal | None
    within_range: bool


def measure(projected: Decimal, low: Decimal, high: Decimal, actual: Decimal) -> Measure:
    error = actual - projected
    pct = None if actual == 0 else (error / actual).quantize(RATIO)
    return Measure(error, pct, low <= actual <= high)


def summary(measures: Sequence[Measure]) -> dict[str, Any]:
    count = len(measures)
    if count < MIN_MEASURED:
        return {
            "enough": False,
            "measured": count,
            "median_abs_error": None,
            "median_abs_pct": None,
            "share_within_range": None,
        }
    pcts = [abs(m.error_pct) for m in measures if m.error_pct is not None]
    return {
        "enough": True,
        "measured": count,
        "median_abs_error": statistics.median(abs(m.error) for m in measures),
        "median_abs_pct": statistics.median(pcts) if pcts else None,
        "share_within_range": (
            Decimal(sum(m.within_range for m in measures)) / Decimal(count)
        ).quantize(RATIO),
    }


def miss_causes(
    projected: Sequence[Projected],
    actual: Sequence[tuple[str, dt.date, str, Decimal, str]],
    large: Decimal,
    tolerance_days: int = 5,
) -> list[dict[str, Any]]:
    """Why an actual fell outside the range. `actual` rows: (account, date, direction, amount, label)."""  # noqa: E501
    causes: list[dict[str, Any]] = []
    left = list(actual)
    for item in projected:
        if item.source_kind == "variable_spend":
            continue
        match = next(
            (
                a
                for a in left
                if a[0] == item.account_id
                and a[2] == item.direction
                and abs((a[1] - item.item_date).days) <= tolerance_days
                and abs(a[3] - item.amount) <= max(item.amount * Decimal("0.1"), Decimal(1))
            ),
            None,
        )
        if match is not None:
            left.remove(match)
        else:
            kind = "late_income" if item.direction == "in" else "did_not_occur"
            causes.append(
                {"kind": kind, "label": item.label, "amount": item.amount, "date": item.item_date}
            )
    for account, day, direction, amount, label in left:
        if direction == "out" and amount >= large:
            causes.append(
                {
                    "kind": "unplanned_outflow",
                    "label": label,
                    "amount": amount,
                    "date": day,
                    "account_id": account,
                }
            )
    return causes


def zero() -> Decimal:
    return ZERO

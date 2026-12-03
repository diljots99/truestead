"""Asset allocation and drift (research R9): largest-remainder percentages that sum to 100.00."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal

CLASSES = (
    "equity",
    "debt",
    "hybrid",
    "gold",
    "silver",
    "deposits",
    "retirement",
    "reit_invit",
    "crypto",
    "other",
)
HUNDRED = Decimal(100)
HUNDREDTH = Decimal("0.01")


@dataclass(frozen=True)
class ClassShare:
    asset_class: str
    value: Decimal
    percent: Decimal


def percentages(values: Mapping[str, Decimal]) -> dict[str, Decimal]:
    """Each class's share of the total to two places, adding up to exactly 100.00. Classes with no
    value are left out. An empty or zero total gives an empty result (nothing to allocate)."""
    total = sum((v for v in values.values() if v > 0), Decimal(0))
    if total <= 0:
        return {}
    exact = {k: v / total * HUNDRED for k, v in values.items() if v > 0}
    floors = {k: p.quantize(HUNDREDTH, rounding=ROUND_DOWN) for k, p in exact.items()}
    missing = int((HUNDRED - sum(floors.values())) / HUNDREDTH)
    by_remainder = sorted(exact, key=lambda k: (exact[k] - floors[k], k), reverse=True)
    for key in by_remainder[:missing]:
        floors[key] += HUNDREDTH
    return floors


@dataclass(frozen=True)
class Drift:
    asset_class: str
    actual_percent: Decimal
    target_percent: Decimal
    points: Decimal  # actual - target
    rupees: Decimal  # actual value - target share of total


def drift(
    values: Mapping[str, Decimal], target: Mapping[str, Decimal], total: Decimal
) -> list[Drift]:
    """Where the allocation sits against the owner's target, as information only."""
    actual = percentages(values)
    rows: list[Drift] = []
    for cls in sorted(set(actual) | set(target)):
        a = actual.get(cls, Decimal(0))
        t = target.get(cls, Decimal(0))
        rows.append(
            Drift(
                cls,
                a,
                t,
                a - t,
                (values.get(cls, Decimal(0)) - total * t / HUNDRED).quantize(HUNDREDTH),
            )
        )
    return rows


def validate_split(parts: Mapping[str, Decimal]) -> None:
    """A target or hybrid split must name known classes and add up to exactly 100."""
    unknown = set(parts) - set(CLASSES)
    if unknown:
        raise ValueError(f"Unknown asset class: {sorted(unknown)[0]}.")
    if any(p < 0 for p in parts.values()):
        raise ValueError("A percentage cannot be negative.")
    total = sum(parts.values(), Decimal(0))
    if total != HUNDRED:
        raise ValueError(f"The percentages add up to {total.normalize():f}, not 100.")

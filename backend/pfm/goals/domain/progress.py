"""Progress: the sum of counted source amounts, a fact, never a projection (FR-004, Principle I).

A source whose value cannot be known is listed as Unknown with its reason and adds nothing: the
total then says it excludes unknown sources. It is never counted as ₹0.00.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from pfm.goals.domain.types import ZERO

TENTH = Decimal("0.1")


@dataclass(frozen=True)
class CountedSource:
    """One live source after share, cover and eligibility rules. `counted` None means Unknown."""

    key: str
    kind: str  # account, holding or earmark
    label: str
    counted: Decimal | None
    unknown_reason: str | None = None
    excluded_reason: str | None = None  # for example ineligible: left out, with the reason


@dataclass(frozen=True)
class Progress:
    total: Decimal
    target: Decimal | None
    percent: Decimal | None
    unknown_keys: tuple[str, ...]
    excluded_keys: tuple[str, ...]
    no_money_linked: bool

    @property
    def excludes_unknown(self) -> bool:
        return bool(self.unknown_keys)


def percent_of(total: Decimal, target: Decimal | None) -> Decimal | None:
    """Percent to one decimal place, half-up. None when the target is Unknown or not positive."""
    if target is None or target <= ZERO:
        return None
    return (total * 100 / target).quantize(TENTH, rounding=ROUND_HALF_UP)


def compute(sources: Sequence[CountedSource], target: Decimal | None) -> Progress:
    total = ZERO
    unknown: list[str] = []
    excluded: list[str] = []
    for source in sources:
        if source.excluded_reason is not None:
            excluded.append(source.key)
        elif source.counted is None:
            unknown.append(source.key)
        else:
            total += source.counted
    return Progress(
        total=total,
        target=target,
        percent=percent_of(total, target),
        unknown_keys=tuple(unknown),
        excluded_keys=tuple(excluded),
        no_money_linked=not sources,
    )

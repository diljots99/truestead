"""The structured assumptions list every estimate carries (SC-004)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from pfm.goals.domain.rates import Origin
from pfm.goals.domain.types import ZERO, Assumption


@dataclass(frozen=True)
class SourceRateInfo:
    label: str
    annual_rate: Decimal
    origin: Origin


def build(
    *,
    contribution_basis: str,
    contribution: Decimal | None,
    sources: Sequence[SourceRateInfo],
    horizon_months: int,
    target_basis: str,
    inflation_rate: Decimal | None = None,
    growth: bool = True,
) -> list[Assumption]:
    """Never empty: the contribution basis, the horizon and the target basis are always stated."""
    out = [
        Assumption(
            "contribution",
            "monthly contribution",
            "unknown" if contribution is None else f"{contribution:f}",
            contribution_basis,
        )
    ]
    for source in sources:
        value = f"{source.annual_rate:f}" if growth else f"{ZERO:f}"
        origin = source.origin.value if growth else "no_growth_run"
        note = "rate unknown" if source.origin is Origin.RATE_UNKNOWN and growth else origin
        out.append(Assumption("growth_rate", source.label, value, note))
    out.append(Assumption("future_contributions", "new money", "held as cash and savings", "model"))
    out.append(Assumption("horizon", "projection horizon", f"{horizon_months} months", "model"))
    out.append(Assumption("target", "target amount", target_basis, "goal"))
    if inflation_rate is not None:
        out.append(Assumption("inflation", "target amount", f"{inflation_rate:f}", "goal"))
    return out

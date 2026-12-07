"""Emergency-fund target and the cause of its month-to-month change (research R8, R9).

target = months x (average monthly essential spending + current monthly EMIs). Either input
Unknown makes the target Unknown, never a partial figure.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from pfm.goals.domain.types import round_paisa


@dataclass(frozen=True)
class Inputs:
    months_multiple: int
    essential_average: Decimal
    emi_total: Decimal


def computed_target(
    months_multiple: int, essential_average: Decimal | None, emi_total: Decimal | None
) -> Decimal | None:
    if essential_average is None or emi_total is None:
        return None
    return round_paisa(months_multiple * (essential_average + emi_total))


def effective_target(computed: Decimal | None, override: Decimal | None) -> Decimal | None:
    """The owner's override when set; the computed figure stays visible beside it."""
    return override if override is not None else computed


def cause(previous: Inputs | None, current: Inputs) -> dict[str, str]:
    """Split the change from the previous snapshot into three parts that add up exactly:
    essential spending, EMIs (both at the old multiple) and the multiple (at the new inputs)."""
    if previous is None:
        return {}
    m0, m1 = previous.months_multiple, current.months_multiple
    essential = m0 * (current.essential_average - previous.essential_average)
    emi = m0 * (current.emi_total - previous.emi_total)
    multiple = (m1 - m0) * (current.essential_average + current.emi_total)
    return {
        "essential_delta": f"{round_paisa(essential):f}",
        "emi_delta": f"{round_paisa(emi):f}",
        "multiple_delta": f"{round_paisa(multiple):f}",
    }

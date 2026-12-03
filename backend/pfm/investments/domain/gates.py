"""Statement gates: unit balance for funds and shares, money balance for EPF and PPF (FR-006).

A gate is a pure function. A failure posts nothing and sends the statement to review. The unit
gate compares exactly at the registrar's stated decimals: it never rounds a difference away.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal


@dataclass(frozen=True)
class GateCheck:
    passed: bool
    expected: Decimal
    stated: Decimal
    difference: Decimal
    reason: str = ""


def _at(value: Decimal, decimals: int) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)


def unit_gate(
    opening: Decimal, added: Decimal, removed: Decimal, closing: Decimal, decimals: int
) -> GateCheck:
    """opening + added - removed must equal closing exactly at `decimals`."""
    expected = _at(opening + added - removed, decimals)
    stated = _at(closing, decimals)
    diff = stated - expected
    if diff == 0:
        return GateCheck(True, expected, stated, diff)
    return GateCheck(
        False,
        expected,
        stated,
        diff,
        f"Units do not balance: {expected:f} computed, {stated:f} stated.",
    )


def money_gate(
    opening: Decimal,
    contributions: Decimal,
    interest: Decimal,
    withdrawals: Decimal,
    closing: Decimal,
) -> GateCheck:
    """EPF and PPF: opening + contributions + interest - withdrawals = closing, to the paisa."""
    expected = _at(opening + contributions + interest - withdrawals, 2)
    stated = _at(closing, 2)
    diff = stated - expected
    if diff == 0:
        return GateCheck(True, expected, stated, diff)
    return GateCheck(
        False,
        expected,
        stated,
        diff,
        f"The balance does not add up: {expected:f} computed, {stated:f} stated.",
    )

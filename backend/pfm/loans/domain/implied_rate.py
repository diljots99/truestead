"""The rate a statement's interest implies, compared with the recorded rate (FR-014, R7)."""

from __future__ import annotations

from decimal import Decimal

from pfm.loans.domain.values import HUNDRED


def implied_annual_rate(
    interest: Decimal, opening: Decimal, months: Decimal = Decimal(1)
) -> Decimal | None:
    """Percent per year from one period's interest on the opening principal; None when there is
    nothing to measure against."""
    if opening <= 0 or months <= 0:
        return None
    return (interest * 12 * HUNDRED / (opening * months)).quantize(Decimal("0.0001"))


def rate_differs(implied: Decimal | None, recorded: Decimal | None, tolerance_pp: Decimal) -> bool:
    """True when both are known and differ by more than the tolerance (percentage points)."""
    if implied is None or recorded is None:
        return False
    return abs(implied - recorded) > tolerance_pp

"""Interest estimate (R7, OQ-7): a labelled estimate, never a fact."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

PAISA = Decimal("0.01")
HUNDRED = Decimal(100)


@dataclass(frozen=True)
class InterestEstimate:
    interest: Decimal
    gst: Decimal
    total: Decimal


def estimate_interest(
    unpaid: Decimal, monthly_rate_pct: Decimal, gst_rate_pct: Decimal
) -> InterestEstimate:
    """unpaid x monthly rate, then GST on that, each rounded half-up to the paisa."""
    interest = (max(unpaid, Decimal(0)) * monthly_rate_pct / HUNDRED).quantize(
        PAISA, rounding=ROUND_HALF_UP
    )
    gst = (interest * gst_rate_pct / HUNDRED).quantize(PAISA, rounding=ROUND_HALF_UP)
    return InterestEstimate(interest, gst, interest + gst)


@dataclass(frozen=True)
class EstimateComparison:
    actual: Decimal
    estimate: Decimal
    difference: Decimal  # actual minus estimate


def actual_vs_estimate(actual: Decimal, estimate: Decimal) -> EstimateComparison:
    return EstimateComparison(actual, estimate, actual - estimate)

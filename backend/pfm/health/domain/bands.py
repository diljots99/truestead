"""Piecewise-linear band mapping in Decimal (research R3) and band validation (Q12)."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from itertools import pairwise

from pfm.health.domain.types import LOWER_IS_BETTER, BandPoint, Key

ZERO, HUNDRED = Decimal(0), Decimal(100)


class BandError(ValueError):
    pass


def validate(key: Key, points: Sequence[BandPoint]) -> None:
    if len(points) < 2:
        raise BandError("A band needs at least two points.")
    for p in points:
        if not ZERO <= p.score <= HUNDRED:
            raise BandError("Scores run from 0 to 100.")
    for a, b in pairwise(points):
        if b.threshold <= a.threshold:
            raise BandError("Thresholds must rise from one point to the next.")
        if key in LOWER_IS_BETTER and b.score > a.score:
            raise BandError("For this measure the score can only fall as the figure rises.")
        if key not in LOWER_IS_BETTER and b.score < a.score:
            raise BandError("For this measure the score can only rise as the figure rises.")


def score_for(points: Sequence[BandPoint], metric: Decimal) -> Decimal:
    """Clamp outside the end points; interpolate between; a threshold takes its own score."""
    if metric <= points[0].threshold:
        return points[0].score
    if metric >= points[-1].threshold:
        return points[-1].score
    for a, b in pairwise(points):
        if metric == b.threshold:
            return b.score
        if a.threshold <= metric < b.threshold:
            span = b.threshold - a.threshold
            return a.score + (b.score - a.score) * (metric - a.threshold) / span
    raise AssertionError("unreachable: points are validated")  # pragma: no cover

"""Contribution averages (research R6, OQ-16): the mean net contribution over the last up to six
completed months in which the goal had a live source. Negative months stay in."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

from pfm.goals.domain.types import ZERO, round_paisa


def average(net_by_month: Sequence[Decimal], min_months: int = 2) -> Decimal | None:
    """None ("not projectable") when fewer than `min_months` months of history exist."""
    if len(net_by_month) < min_months or not net_by_month:
        return None
    return round_paisa(sum(net_by_month, ZERO) / len(net_by_month))

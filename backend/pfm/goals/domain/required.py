"""The required monthly contribution (research R5): rounded up to the paisa so the target is met."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal, localcontext

from pfm.goals.domain.projection import SimSource, future_value
from pfm.goals.domain.types import ONE, ZERO, ceil_paisa

PRECISION = 34


def required_contribution(
    sources: Sequence[SimSource],
    target: Decimal,
    months: int,
    contribution_monthly_rate: Decimal,
    *,
    growth: bool = True,
) -> Decimal:
    """The monthly amount that reaches `target` in `months` (contributions added at month end).

    With growth, existing sources are grown for `months`, and the new money is assumed to be held
    as cash and savings at `contribution_monthly_rate`. Without growth it is the plain shortfall
    divided by the months. Zero when the sources already reach the target."""
    if months <= 0:
        return ZERO
    with localcontext() as ctx:
        ctx.prec = PRECISION
        have = future_value(sources, months, growth=growth)
        gap = target - have
        if gap <= ZERO:
            return ZERO
        if not growth or contribution_monthly_rate == ZERO:
            return ceil_paisa(gap / months)
        annuity = ((ONE + contribution_monthly_rate) ** months - ONE) / contribution_monthly_rate
        return ceil_paisa(gap / annuity)

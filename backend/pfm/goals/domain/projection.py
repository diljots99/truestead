"""The projection engine (research R5): a month-by-month Decimal simulation.

Each month every source grows at its own monthly rate, then the contribution is added. Month 0 is
the as-of month. The first month at which the total reaches the target is the completion month.
Two runs are always made: with the stated growth rates and with no growth at all.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, localcontext
from enum import StrEnum

from pfm.goals.domain.types import HORIZON_MONTHS, ONE, ZERO, add_months, month_index

PRECISION = 34


class Outcome(StrEnum):
    REACHED = "reached"
    ALREADY = "already_reached"
    NOT_REACHED = "not_reached"  # contributions do not cover it, growth does not either
    BEYOND_HORIZON = "beyond_horizon"


@dataclass(frozen=True)
class SimSource:
    """One source's value now and its annual growth rate. After `matures_in` months it grows at
    `after_rate` instead (a deposit that has matured)."""

    value: Decimal
    annual_rate: Decimal
    matures_in: int | None = None
    after_rate: Decimal = ZERO


@dataclass(frozen=True)
class Run:
    outcome: Outcome
    months: int | None  # months from the as-of month; None when not reached
    completion: dt.date | None  # first day of the completion month
    final_total: Decimal


def monthly_rate(annual: Decimal) -> Decimal:
    """(1 + a) ^ (1 / 12) - 1, exact to 34 digits; zero stays zero."""
    if annual == ZERO:
        return ZERO
    with localcontext() as ctx:
        ctx.prec = PRECISION
        return ((ONE + annual).ln() / Decimal(12)).exp() - ONE


def _rates(sources: Sequence[SimSource], growth: bool) -> list[tuple[Decimal, Decimal, int | None]]:
    if not growth:
        return [(ZERO, ZERO, None) for _ in sources]
    return [
        (monthly_rate(s.annual_rate), monthly_rate(s.after_rate), s.matures_in) for s in sources
    ]


def simulate(
    sources: Sequence[SimSource],
    contribution: Decimal,
    target: Decimal,
    as_of: dt.date,
    *,
    growth: bool = True,
    horizon: int = HORIZON_MONTHS,
) -> Run:
    values = [s.value for s in sources]
    rates = _rates(sources, growth)
    with localcontext() as ctx:
        ctx.prec = PRECISION
        total = sum(values, ZERO)
        if total >= target:
            return Run(Outcome.ALREADY, 0, add_months(as_of, 0), total)
        for month in range(1, horizon + 1):
            for i, (rate, after, matures) in enumerate(rates):
                use = after if matures is not None and month > matures else rate
                values[i] = values[i] * (ONE + use)
            total = sum(values, ZERO) + contribution * month
            if total >= target:
                return Run(Outcome.REACHED, month, add_months(as_of, month), total)
        outcome = Outcome.BEYOND_HORIZON if contribution > ZERO else Outcome.NOT_REACHED
        return Run(outcome, None, None, total)


def future_value(sources: Sequence[SimSource], months: int, *, growth: bool = True) -> Decimal:
    """The sources' combined value after `months` with no new contributions."""
    values = [s.value for s in sources]
    rates = _rates(sources, growth)
    with localcontext() as ctx:
        ctx.prec = PRECISION
        for month in range(1, months + 1):
            for i, (rate, after, matures) in enumerate(rates):
                use = after if matures is not None and month > matures else rate
                values[i] = values[i] * (ONE + use)
        return sum(values, ZERO)


def months_to(as_of: dt.date, target_date: dt.date) -> int:
    """Whole calendar months from the as-of month to the target month (negative when past)."""
    return month_index(target_date) - month_index(as_of)

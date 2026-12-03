"""XIRR, CAGR and absolute return with Decimal only (research R8). Actual/365."""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, localcontext

from pfm.investments.domain.cashflows import CashFlow

ZERO = Decimal(0)
ONE = Decimal(1)
LOW = Decimal("-0.9999")
HIGH = Decimal(1000)
TOLERANCE = Decimal("1e-12")
MAX_ITERATIONS = 200


@dataclass(frozen=True)
class RateResult:
    rate: Decimal | None  # fraction, 0.1187 = 11.87%
    reason: str = ""  # why it is Unknown

    @property
    def known(self) -> bool:
        return self.rate is not None


def _npv(rate: Decimal, flows: Sequence[tuple[Decimal, Decimal]]) -> Decimal:
    base = ONE + rate
    return sum((amount / base**years for years, amount in flows), ZERO)


def _slope(rate: Decimal, flows: Sequence[tuple[Decimal, Decimal]]) -> Decimal:
    base = ONE + rate
    return sum((-years * amount / base ** (years + ONE) for years, amount in flows), ZERO)


def xirr(cash_flows: Sequence[CashFlow]) -> RateResult:
    flows = [f for f in cash_flows if f.amount != 0]
    if not any(f.amount < 0 for f in flows) or not any(f.amount > 0 for f in flows):
        return RateResult(None, "The flows have no outflow and inflow pair, so no rate exists.")
    first = min(f.on for f in flows)
    pairs = [(Decimal((f.on - first).days) / Decimal(365), f.amount) for f in flows]
    with localcontext() as ctx:
        ctx.prec = 40
        rate = _newton(pairs)
        if rate is None:
            rate = _bisect(pairs)
    if rate is None:
        return RateResult(None, "The rate did not converge, so it is shown as Unknown.")
    return RateResult(rate)


def _newton(pairs: Sequence[tuple[Decimal, Decimal]]) -> Decimal | None:
    rate = Decimal("0.1")
    for _ in range(MAX_ITERATIONS):
        slope = _slope(rate, pairs)
        if slope == 0:
            return None
        step = _npv(rate, pairs) / slope
        nxt = rate - step
        if nxt <= LOW or nxt >= HIGH:
            return None
        if abs(nxt - rate) < TOLERANCE:
            return nxt
        rate = nxt
    return None  # pragma: no cover - the loop only ends here without converging


def _bisect(pairs: Sequence[tuple[Decimal, Decimal]]) -> Decimal | None:
    lo, hi = LOW, HIGH
    f_lo, f_hi = _npv(lo, pairs), _npv(hi, pairs)
    if f_lo == 0:  # pragma: no cover - an exact root at the bracket edge
        return lo
    if f_hi == 0:  # pragma: no cover - an exact root at the bracket edge
        return hi
    if (f_lo > 0) == (f_hi > 0):
        return None
    for _ in range(MAX_ITERATIONS):
        mid = (lo + hi) / 2
        f_mid = _npv(mid, pairs)
        if f_mid == 0 or (hi - lo) / 2 < TOLERANCE:
            return mid
        if (f_mid > 0) == (f_lo > 0):
            lo, f_lo = mid, f_mid
        else:
            hi = mid
    return (lo + hi) / 2  # pragma: no cover - the loop only ends here without converging


def cagr(start: Decimal, end: Decimal, start_date: dt.date, end_date: dt.date) -> RateResult:
    days = (end_date - start_date).days
    if start <= 0 or end < 0 or days <= 0:
        return RateResult(None, "A growth rate needs a positive start value and a later end date.")
    with localcontext() as ctx:
        ctx.prec = 40
        return RateResult((end / start) ** (Decimal(365) / Decimal(days)) - ONE)


def absolute_return(end_value: Decimal, inflows: Decimal, outflows: Decimal) -> RateResult:
    """(end value + inflows - outflows) / outflows; Unknown when nothing was put in."""
    if outflows <= 0:
        return RateResult(None, "Nothing was invested, so no return can be shown.")
    return RateResult((end_value + inflows - outflows) / outflows)


def period_flows(
    flows: Sequence[CashFlow],
    start: dt.date,
    end: dt.date,
    start_value: Decimal | None,
    end_value: Decimal | None,
) -> list[CashFlow] | None:
    """Flows for a period return: the start value as an outflow on the start date, the flows inside
    the period, the end value as an inflow. A missing start or end value gives None (Unknown)."""
    if start_value is None or end_value is None:
        return None
    inside = [f for f in flows if start < f.on <= end]
    return [CashFlow(start, -start_value), *inside, CashFlow(end, end_value)]

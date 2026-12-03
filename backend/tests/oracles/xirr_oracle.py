"""Independent XIRR oracle (T010): exact rational arithmetic, no shared code with the product.

Solves sum(amount_i / (1 + r) ** (days_i / 365)) = 0 by bisection on a Fraction rate. Used by the
unit and property tests to check `pfm.investments.domain.returns.xirr` to a tolerance, with no
third-party dependency.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from fractions import Fraction


def _npv(rate: float, flows: Sequence[tuple[dt.date, Fraction]], first: dt.date) -> float:
    total = 0.0
    for day, amount in flows:
        years = (day - first).days / 365
        total += float(amount) / (1.0 + rate) ** years
    return total


def xirr(flows: Sequence[tuple[dt.date, Fraction]]) -> float | None:
    """The annual rate as a fraction, or None when the flows have no sign change."""
    if not any(a < 0 for _, a in flows) or not any(a > 0 for _, a in flows):
        return None
    first = min(d for d, _ in flows)
    low, high = -0.999999, 1e6
    f_low, f_high = _npv(low, flows, first), _npv(high, flows, first)
    if f_low * f_high > 0:
        return None
    for _ in range(300):
        mid = (low + high) / 2
        f_mid = _npv(mid, flows, first)
        if f_low * f_mid <= 0:
            high = mid
        else:
            low, f_low = mid, f_mid
    return (low + high) / 2

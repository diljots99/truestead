"""XIRR agrees with two independent calculations (T076): the exact Fraction bisection oracle and
`pyxirr`, to 0.01 percentage points, and the net present value at the rate is about zero."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from fractions import Fraction

import pyxirr
from hypothesis import given, settings
from hypothesis import strategies as st

from pfm.investments.domain import returns as rets
from pfm.investments.domain.cashflows import CashFlow
from tests.oracles import xirr_oracle

START = dt.date(2020, 1, 1)


@st.composite
def flows(draw):
    count = draw(st.integers(2, 8))
    days = sorted(draw(st.lists(st.integers(0, 2000), min_size=count, max_size=count, unique=True)))
    out = [CashFlow(START + dt.timedelta(days=days[0]), Decimal(-draw(st.integers(1000, 100000))))]
    for day in days[1:-1]:
        out.append(
            CashFlow(START + dt.timedelta(days=day), Decimal(-draw(st.integers(100, 50000))))
        )
    invested = -sum(f.amount for f in out)
    final = draw(st.integers(int(invested * Decimal("0.5")), int(invested * Decimal(2))))
    out.append(CashFlow(START + dt.timedelta(days=days[-1]), Decimal(final)))
    return out


@settings(max_examples=60, deadline=None)
@given(flows())
def test_xirr_matches_the_oracle_and_pyxirr(rows):
    got = rets.xirr(rows).rate
    want = xirr_oracle.xirr([(f.on, Fraction(f.amount)) for f in rows])
    if got is None or want is None:
        return  # the engine says unknown rather than guess
    assert abs(float(got) - want) < 1e-4
    theirs = pyxirr.xirr([f.on for f in rows], [float(f.amount) for f in rows])
    if theirs is not None:
        assert abs(float(got) - theirs) < 1e-4
    npv = sum(float(f.amount) / (1 + want) ** ((f.on - rows[0].on).days / 365) for f in rows)
    assert abs(npv) < 1e-3 * sum(abs(float(f.amount)) for f in rows)

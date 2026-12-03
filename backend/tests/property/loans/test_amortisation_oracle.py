import datetime as dt
from decimal import Decimal as D

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from pfm.loans.domain import amortisation as engine
from pfm.loans.domain.amortisation import TermSpec
from tests.support.amortisation_oracle import oracle_schedule

pytestmark = pytest.mark.property
START = dt.date(2026, 1, 31)


@settings(max_examples=60, deadline=None)
@given(
    principal=st.integers(10_000, 5_000_000),
    rate=st.integers(0, 3000),
    months=st.integers(1, 120),
    day=st.integers(1, 31),
    daily=st.booleans(),
    up=st.booleans(),
)
def test_engine_equals_oracle(
    principal: int, rate: int, months: int, day: int, daily: bool, up: bool
) -> None:
    rate_text = f"{D(rate) / 100}"
    sched = engine.build(
        D(principal),
        START,
        [TermSpec(START, D(rate_text), None, months)],
        emi_day=day,
        method=engine.DAILY_ACTUAL_365 if daily else engine.MONTHLY_REDUCING,
        emi_up=up,
    )
    expected = oracle_schedule(str(principal), rate_text, months, START, day, daily=daily, up=up)
    assert [(r.due_date, r.closing) for r in sched.rows] == [
        (due, D(c.numerator) / D(c.denominator)) for due, _, _, c, _ in expected
    ]
    assert sum(r.principal for r in sched.rows) == D(principal)

import datetime as dt
from decimal import Decimal as D

import pytest

from pfm.loans.domain import amortisation as engine
from pfm.loans.domain.amortisation import PartPayment, ScheduleError, TermSpec
from pfm.loans.domain.values import add_months, emi_closed_form
from tests.support.amortisation_oracle import oracle_schedule

START = dt.date(2026, 1, 15)


def terms(rate: str = "12", emi: str | None = None, months: int | None = 12) -> list[TermSpec]:
    return [TermSpec(START, D(rate), D(emi) if emi else None, months)]


def test_emi_closed_form_and_rounding() -> None:
    assert emi_closed_form(D("100000"), D("12"), 12, False) == D("8884.88")
    assert emi_closed_form(D("100000"), D("12"), 12, True) == D("8884.88")
    assert emi_closed_form(D("1200"), D("0"), 12, False) == D("100.00")
    assert emi_closed_form(D("1000"), D("10"), 3, True) >= emi_closed_form(
        D("1000"), D("10"), 3, False
    )
    with pytest.raises(ValueError):
        emi_closed_form(D("1"), D("1"), 0, False)


def test_add_months_clamps_to_month_end() -> None:
    assert add_months(dt.date(2026, 1, 31), 1) == dt.date(2026, 2, 28)
    assert add_months(dt.date(2026, 1, 31), 2, 31) == dt.date(2026, 3, 31)
    assert add_months(dt.date(2026, 12, 15), 1) == dt.date(2027, 1, 15)


@pytest.mark.parametrize("daily", [False, True])
@pytest.mark.parametrize("up", [False, True])
def test_matches_oracle(daily: bool, up: bool) -> None:
    sched = engine.build(
        D("500000"),
        START,
        terms("9.35", months=24),
        emi_day=15,
        method=engine.DAILY_ACTUAL_365 if daily else engine.MONTHLY_REDUCING,
        emi_up=up,
    )
    expected = oracle_schedule("500000", "9.35", 24, START, 15, daily=daily, up=up)
    assert len(sched.rows) == len(expected)
    for row, (due, interest, principal, closing, pay) in zip(sched.rows, expected, strict=True):
        assert (row.due_date, row.interest, row.principal, row.closing, row.emi) == (
            due,
            D(interest.numerator) / D(interest.denominator),
            D(principal.numerator) / D(principal.denominator),
            D(closing.numerator) / D(closing.denominator),
            D(pay.numerator) / D(pay.denominator),
        )
    assert sched.rows[-1].closing == 0
    assert sched.end_date == sched.rows[-1].due_date
    assert sched.total_interest == sum(r.interest for r in sched.rows)


def test_first_row_split_example() -> None:
    sched = engine.build(D("2295000"), START, terms("12", emi="32500.00", months=None))
    assert sched.rows[0].interest == D("22950.00")
    assert sched.rows[0].principal == D("9550.00")


def test_start_on_emi_day_skips_to_next_month() -> None:
    sched = engine.build(D("1000"), START, terms("10", months=3), emi_day=15)
    assert sched.rows[0].due_date == dt.date(2026, 2, 15)


def test_emi_given_and_tenure_derived() -> None:
    sched = engine.build(D("10000"), START, terms("0", emi="3000", months=None))
    assert len(sched.rows) == 4
    assert sched.rows[-1].emi == D("1000.00")


def test_rate_change_with_tenure_kept_and_emi_kept() -> None:
    base = [TermSpec(START, D("10"), None, 12)]
    changed = [*base, TermSpec(dt.date(2026, 5, 1), D("12"), None, 9)]
    kept_emi = [*base, TermSpec(dt.date(2026, 5, 1), D("12"), D("8800"), None)]
    a = engine.build(D("100000"), START, changed)
    b = engine.build(D("100000"), START, kept_emi)
    plain = engine.build(D("100000"), START, base)
    assert a.rows[0] == plain.rows[0]
    assert a.rows[-1].due_date == plain.rows[-1].due_date  # tenure kept
    assert a.rows[5].emi > plain.rows[5].emi
    assert b.rows[5].emi == D("8800") or b.rows[5].closing == 0


def test_part_payment_options() -> None:
    base = engine.build(D("480000"), START, terms("13.5", months=36))
    tenure = engine.build(
        D("480000"),
        START,
        terms("13.5", months=36),
        part_payments=[PartPayment(dt.date(2026, 4, 20), D("200000"), "tenure")],
    )
    cut = engine.build(
        D("480000"),
        START,
        terms("13.5", months=36),
        part_payments=[PartPayment(dt.date(2026, 4, 20), D("200000"), "emi", 32)],
    )
    assert len(tenure.rows) < len(base.rows)
    assert len(cut.rows) <= len(base.rows)
    assert cut.rows[-1].emi < base.rows[0].emi
    assert tenure.total_interest < base.total_interest
    early = engine.build(
        D("1000"), START, terms("10", months=4), part_payments=[PartPayment(START, D("400"), "emi")]
    )
    assert early.rows[0].opening == D("600")
    paid_off = engine.build(
        D("1000"),
        START,
        terms("10", months=4),
        part_payments=[PartPayment(dt.date(2026, 2, 15), D("5000"), "tenure")],
    )
    assert len(paid_off.rows) == 1


def test_moratorium_style_zero_emi_and_errors() -> None:
    with pytest.raises(ScheduleError):
        engine.build(D("-1"), START, terms())
    with pytest.raises(ScheduleError):
        engine.build(
            D("1000"), dt.date(2020, 1, 1), [TermSpec(dt.date(2021, 1, 1), D("10"), None, 3)]
        )
    with pytest.raises(ScheduleError):
        engine.build(D("1000"), START, [TermSpec(START, D("10"), None, None)])
    with pytest.raises(ScheduleError):
        engine.build(D("100000"), START, terms("12", emi="500", months=None))
    with pytest.raises(ScheduleError):
        engine.build(D("100000"), START, terms("0", emi="1", months=None), max_rows=5)
    assert engine.build(D("0"), START, terms()).rows == ()


def test_outstanding_after() -> None:
    sched = engine.build(D("1000"), START, terms("10", months=4))
    assert engine.outstanding_after(sched.rows, dt.date(2026, 1, 20), D("1000")) == D("1000")
    assert (
        engine.outstanding_after(sched.rows, sched.rows[1].due_date, D("1000"))
        == sched.rows[1].closing
    )

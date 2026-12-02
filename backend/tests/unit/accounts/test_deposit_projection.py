"""T084: deposit dates, projections and closing arithmetic (research R9)."""

from __future__ import annotations

import datetime as dt
from decimal import ROUND_HALF_UP, Decimal

import pytest

from pfm.accounts.domain import deposits as d

D = dt.date
Q = Decimal("0.01")


def close(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) < Decimal("1e-20")


def paisa(value: Decimal) -> Decimal:
    return value.quantize(Q, rounding=ROUND_HALF_UP)


def test_a_one_year_quarterly_fd_matches_the_published_bank_calculator_figure() -> None:
    # ₹1,00,000 at 7% for one year, compounded quarterly: ₹1,07,185.90 (1.0175 to the fourth)
    p = d.fd_projection(Decimal(100000), Decimal(7), "quarterly", D(2026, 1, 1), D(2027, 1, 1))
    assert paisa(p.maturity_amount) == Decimal("107185.90")
    assert "Quarterly compounding" in p.method and "actual/365" in p.method


def test_whole_periods_compound_and_the_remaining_days_are_simple_interest() -> None:
    # 15 months at 7%, quarterly: five whole quarters; no days remain
    five = d.fd_projection(Decimal(100000), Decimal(7), "quarterly", D(2026, 1, 1), D(2027, 4, 1))
    assert close(five.maturity_amount, Decimal(100000) * Decimal("1.0175") ** 5)
    # 400 days: four quarters (to 1 Jan 2027), then 35 days of simple interest at actual/365
    p = d.fd_projection(Decimal(100000), Decimal(7), "quarterly", D(2026, 1, 1), D(2027, 2, 5))
    expected = Decimal(100000) * Decimal("1.0175") ** 4 * (1 + Decimal("0.07") * 35 / 365)
    assert close(p.maturity_amount, expected)


@pytest.mark.parametrize(
    ("compounding", "factor", "label"),
    [
        ("monthly", (1 + Decimal("0.08") / 12) ** 12, "Monthly"),
        ("quarterly", (1 + Decimal("0.08") / 4) ** 4, "Quarterly"),
        ("half_yearly", (1 + Decimal("0.08") / 2) ** 2, "Half-yearly"),
        ("yearly", Decimal("1.08"), "Yearly"),
        ("simple", Decimal("1.08"), "Simple"),
    ],
)
def test_every_compounding_option_for_one_year(
    compounding: str, factor: Decimal, label: str
) -> None:
    p = d.fd_projection(Decimal(1000), Decimal(8), compounding, D(2026, 1, 1), D(2027, 1, 1))
    assert paisa(p.maturity_amount) == paisa(Decimal(1000) * factor)
    assert p.method.startswith(label)


def test_simple_interest_counts_the_actual_days() -> None:
    p = d.fd_projection(Decimal(36500), Decimal(10), "simple", D(2026, 1, 1), D(2026, 7, 1))
    assert close(p.maturity_amount, Decimal(36500) * (1 + Decimal("0.10") * 181 / 365))


def test_a_five_year_quarterly_fd_is_close_to_the_published_figure() -> None:
    p = d.fd_projection(Decimal(100000), Decimal(7), "quarterly", D(2026, 1, 1), D(2031, 1, 1))
    assert abs(paisa(p.maturity_amount) - Decimal("141478.00")) < Decimal(1)


def test_a_recurring_deposit_matches_the_standard_bank_formula() -> None:
    # M = R x [(1 + i)^n - 1] / (1 - (1 + i)^(-1/3)), i = rate/4, n quarters (SBI's published form)
    i, n = Decimal("0.07") / 4, Decimal(4)
    closed_form = Decimal(5000) * ((1 + i) ** n - 1) / (1 - (1 + i) ** (Decimal(-1) / 3))
    p = d.rd_projection(Decimal(5000), Decimal(7), D(2026, 1, 1), D(2027, 1, 1))
    assert abs(p.maturity_amount - closed_form) < Decimal("0.000001")
    assert "each monthly instalment" in p.method


def test_results_keep_full_precision_and_round_only_for_display() -> None:
    p = d.fd_projection(Decimal(100000), Decimal(7), "quarterly", D(2026, 1, 1), D(2027, 1, 1))
    assert p.maturity_amount != paisa(p.maturity_amount)
    assert len(str(p.maturity_amount).split(".")[1]) > 10


def test_maturity_dates_clamp_to_the_end_of_a_short_month() -> None:
    assert d.maturity_date(D(2026, 1, 31), 1, 0) == D(2026, 2, 28)
    assert d.maturity_date(D(2026, 1, 15), 12, 0) == D(2027, 1, 15)
    assert d.maturity_date(D(2026, 1, 15), 6, 10) == D(2026, 7, 25)
    assert d.maturity_date(D(2026, 1, 15), 0, 90) == D(2026, 4, 15)
    assert d.add_months(D(2026, 12, 31), 2) == D(2027, 2, 28)
    with pytest.raises(d.DepositRuleError):
        d.maturity_date(D(2026, 1, 1), 0, 0)
    with pytest.raises(d.DepositRuleError):
        d.maturity_date(D(2026, 1, 1), -1, 5)


def test_whole_months_counts_complete_months_only() -> None:
    assert d.whole_months(D(2026, 1, 15), D(2026, 4, 15)) == 3
    assert d.whole_months(D(2026, 1, 15), D(2026, 4, 14)) == 2
    assert d.whole_months(D(2026, 1, 31), D(2026, 2, 28)) == 1


def test_bad_terms_are_refused() -> None:
    start, end = D(2026, 1, 1), D(2027, 1, 1)
    for call in (
        lambda: d.fd_projection(Decimal(0), Decimal(7), "quarterly", start, end),
        lambda: d.fd_projection(Decimal(1), Decimal(0), "quarterly", start, end),
        lambda: d.fd_projection(Decimal(1), Decimal(7), "quarterly", end, start),
        lambda: d.fd_projection(Decimal(1), Decimal(7), "weekly", start, end),
        lambda: d.rd_projection(Decimal(0), Decimal(7), start, end),
        lambda: d.rd_projection(Decimal(1), Decimal(0), start, end),
        lambda: d.rd_projection(Decimal(1), Decimal(7), start, D(2026, 1, 20)),
    ):
        with pytest.raises(d.DepositRuleError):
            call()


def test_closing_posts_interest_when_more_was_paid_and_a_penalty_when_less() -> None:
    held = Decimal("100000")
    assert d.closing(held, Decimal("107000"), Decimal(0)) == d.Closing(
        "final_interest", Decimal("7000")
    )
    assert d.closing(held, Decimal("106300"), Decimal("700")) == d.Closing(
        "final_interest", Decimal("7000")
    )
    assert d.closing(held, Decimal("99000"), Decimal(0)) == d.Closing("penalty", Decimal("1000"))
    assert d.closing(held, held, Decimal(0)) == d.Closing("none", Decimal(0))
    for payout, tds in (
        ("-1", "0"),
        ("100", "-1"),
        ("99000", "5000"),
        ("99000", "5"),
        ("99995", "5"),
    ):
        with pytest.raises(d.DepositRuleError):
            d.closing(held, Decimal(payout), Decimal(tds))

import datetime as dt
from decimal import Decimal

from pfm.health.domain import metrics as m
from pfm.health.domain import metrics_optional as mo
from pfm.health.domain.types import Reason

D = Decimal


def flows(*rows: tuple[str, str]) -> list[m.MonthFlowFigures]:
    return [m.MonthFlowFigures(f"2026-0{i + 1}", D(a), D(b)) for i, (a, b) in enumerate(rows)]


def test_savings_is_sum_over_sum_not_mean_of_rates() -> None:
    # a bonus month: mean of rates would be (0.5 + 0.0)/2 = 0.25; sum over sum is 0.3333
    value = m.savings_rate(flows(("100", "50"), ("200", "200")))
    assert round(D(str(value)), 4) == D("0.1667")


def test_savings_negative_and_no_income() -> None:
    assert m.savings_rate(flows(("100", "150"))) == D("-0.5")
    assert m.savings_rate(flows(("0", "10"))) is Reason.NO_INCOME


def test_debt_ratio() -> None:
    assert m.debt_service_ratio(D(0), D(100)) == D(0)
    assert m.debt_service_ratio(D(10), D(0)) is Reason.NO_INCOME
    assert round(D(str(m.debt_service_ratio(D("147345"), D("540000")))), 3) == D("0.273")


def test_liquidity_months() -> None:
    value = m.liquidity_months(D(300000), D(54000), D(60000), D(49115))
    assert round(D(str(value)), 2) == D("3.24")
    assert m.liquidity_months(D(1), D(1), D(0), D(0)) is Reason.NO_INCOME


def test_investment_share() -> None:
    assert round(D(str(m.investment_share(D(1086000), D(1490000)))), 3) == D("0.729")
    assert m.investment_share(D(0), D(0)) is Reason.NO_ASSETS


def test_optional_metrics() -> None:
    assert mo.utilisation(D(30), D(100)) == D("0.3")
    assert mo.utilisation(D(1), D(0)) is Reason.NO_ASSETS
    assert mo.insurance_cover(D(5), D(10)) == D("0.5")
    assert mo.insurance_cover(D(5), D(0)) is Reason.NO_TARGETS_SET
    assert mo.goal_progress(1, 4) == D("0.25")
    assert mo.goal_progress(0, 0) is Reason.NO_ACTIVE_GOALS


def test_credit_score_mapping() -> None:
    assert mo.credit_score(D(750), D(300), D(900)) == (D(750), False)
    mapped = mo.credit_score(D(500), D(0), D(1000))
    assert mapped == (D(600), False)
    assert mo.credit_score(D(5), D(10), D(10)) is Reason.NO_CREDIT_REPORT


def test_old_report() -> None:
    assert mo.report_is_old(dt.date(2025, 11, 29), dt.date(2026, 11, 30))
    assert not mo.report_is_old(dt.date(2025, 11, 30), dt.date(2026, 11, 30))

from decimal import Decimal

from pfm.forecast.domain import engine, income
from tests.support.forecast_builders import PARAMS, D, acct, item, snap


def salary(day):
    return item(day, "a", "in", 180000, source_ref="salary", is_salary=True, label="Salary")


def test_unfulfilled_income_past_its_date_is_late_and_projected_tomorrow():
    s = snap([acct("a", 1000)], [salary(D(2026, 12, 1))])
    base = engine.build_forecast(s, PARAMS)
    assert [(i.status, i.item_date) for i in income.late_income(base)] == [("late", D(2026, 12, 3))]


def test_seven_day_sensitivity_reports_differences_and_new_flags():
    out = item(D(2026, 12, 5), "a", "out", 5000, source_ref="bill")
    s = snap([acct("a", 1000)], [salary(D(2026, 11, 30)), out])
    base = engine.build_forecast(s, PARAMS)
    delayed_snapshot = income.delayed_snapshot(s, PARAMS)
    assert delayed_snapshot is not None
    assert delayed_snapshot.items[0].date == D(2026, 12, 9)  # today + 7
    sens = income.sensitivity(base, engine.build_forecast(delayed_snapshot, PARAMS))
    assert sens["late_items"] == ["Salary"]
    assert [f.first_breach_date for f in sens["new_flags"]] == [D(2026, 12, 5)]
    assert sens["largest_dip"] == -180000
    assert sens["horizons"][0]["difference"] == 0  # same money arrives, only later


def test_no_late_income_means_no_sensitivity_snapshot():
    s = snap(
        [acct("a", 1000)],
        [salary(D(2026, 12, 20)), item(D(2026, 11, 20), "a", "out", 5, source_ref="x")],
    )
    assert income.delayed_snapshot(s, PARAMS) is None
    base = engine.build_forecast(s, PARAMS)
    assert income.sensitivity(base, base)["largest_dip"] == Decimal(0)

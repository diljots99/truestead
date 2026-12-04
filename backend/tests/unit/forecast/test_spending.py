from decimal import Decimal

from pfm.forecast.domain import spending as s
from pfm.forecast.domain.model import SpendEntry
from tests.support.forecast_builders import AS_OF, PARAMS, D, spend_history


def test_history_months_are_complete_months_before_as_of():
    assert s.history_months(AS_OF, 3) == ["2026-09", "2026-10", "2026-11"]
    assert s.history_months(D(2026, 2, 1), 2) == ["2025-12", "2026-01"]


def test_median_low_high_per_category_with_even_months_rounded_half_up():
    entries = list(spend_history(per_month=30000, months=4))
    entries.append(SpendEntry("x", D(2026, 11, 20), "groceries", "a", "liquid", Decimal("1.01")))
    profile = s.estimate(tuple(entries), (), AS_OF, PARAMS)
    row = profile.estimates[0]
    assert (row.months_used, row.low_monthly, row.high_monthly) == (4, 30000, Decimal("30001.01"))
    assert row.typical_monthly == Decimal("30000.00")  # mean of the middle two, at currency scale


def test_fewer_than_two_months_gives_no_estimate_and_says_so():
    profile = s.estimate(spend_history(months=1), (), AS_OF, PARAMS)
    assert not profile.has_estimate and profile.months_used == 1
    assert s.daily_rows(profile, AS_OF, D(2027, 1, 1)) == []
    assert s.monthly_totals(profile, AS_OF, D(2027, 1, 1)) == []


def test_uses_what_exists_when_under_six_months():
    profile = s.estimate(spend_history(months=3), (), AS_OF, PARAMS)
    assert profile.has_estimate and profile.months_used == 3


def test_outlier_is_removed_listed_and_can_be_included():
    big = SpendEntry("big", D(2026, 11, 9), "groceries", "a", "liquid", Decimal(200000))
    entries = (*spend_history(), big)
    removed = s.estimate(entries, (), AS_OF, PARAMS).estimates[0]
    assert removed.outlier_entry_ids == ("big",) and removed.high_monthly == 30000
    counted = s.estimate(entries, ("big",), AS_OF, PARAMS).estimates[0]
    assert counted.outlier_entry_ids == () and counted.included_outlier_entry_ids == ("big",)
    assert counted.high_monthly == 230000


def test_weekday_profile_sums_to_one_and_liquid_and_card_are_apart():
    entries = (*spend_history(), *spend_history(funding="card", per_month=9000))
    profile = s.estimate(entries, (), AS_OF, PARAMS)
    assert abs(sum(profile.weekday_weights) - 1) < Decimal("1e-20")
    assert profile.totals("liquid")[0] == 30000 and profile.totals("card")[0] == 9000
    assert profile.account_shares == (("a", Decimal(180000)),)


def test_zero_total_falls_back_to_even_weekdays():
    zero = tuple(
        SpendEntry(f"z{n}", D(2026, n, 3), "c", "a", "liquid", Decimal(0)) for n in (10, 11)
    )
    profile = s.estimate(zero, (), AS_OF, PARAMS)
    assert profile.weekday_weights[0] == Decimal(1) / 7


def test_daily_allocation_sums_to_month_to_the_paisa():
    profile = s.estimate(spend_history(per_month=30001), (), AS_OF, PARAMS)
    end = D(2027, 12, 2)
    rows = s.daily_rows(profile, AS_OF, end)
    by_month: dict[str, Decimal] = {}
    for day, _acc, amount, low, high in rows:
        assert low <= amount <= high
        by_month[f"{day.year}-{day.month}"] = by_month.get(f"{day.year}-{day.month}", 0) + amount
    assert by_month["2027-1"] == Decimal("30001.00")
    assert min(d for d, *_ in rows) == D(2026, 12, 3)
    monthly = {
        key: typ
        for key, fund, typ, _lo, _hi in s.monthly_totals(profile, AS_OF, end)
        if fund == "liquid"
    }
    assert monthly["2027-01"] == Decimal("30001.00")
    assert monthly["2026-12"] == by_month["2026-12"]


def test_two_accounts_split_by_history_share():
    a = spend_history(account="a", per_month=30000)
    b = tuple(
        SpendEntry(e.entry_id + "b", e.date, e.category_id, "b", "liquid", e.amount / 3) for e in a
    )
    profile = s.estimate((*a, *b), (), AS_OF, PARAMS)
    rows = s.daily_rows(profile, AS_OF, D(2027, 1, 31))
    jan = {acc: sum(r[2] for r in rows if r[0].month == 1 and r[1] == acc) for acc in ("a", "b")}
    assert jan["a"] + jan["b"] == profile.totals("liquid")[0]
    assert jan["a"] > jan["b"] > 0


def test_as_of_on_the_last_day_of_a_month_has_no_days_left_in_it():
    as_of = D(2026, 12, 31)
    entries = tuple(
        SpendEntry(f"m{n}", D(2026, n, 3), "c", "a", "liquid", Decimal(1000)) for n in (10, 11)
    )
    profile = s.estimate(entries, (), as_of, PARAMS)
    keys = [k for k, *_ in s.month_amounts(profile, as_of, D(2027, 2, 1))]
    assert keys == ["2027-01", "2027-02"]


def test_a_month_with_no_spending_gives_a_zero_low_bound():
    entries = (
        SpendEntry("a1", D(2026, 10, 3), "c1", "a", "liquid", Decimal(1000)),
        SpendEntry("a2", D(2026, 11, 3), "c2", "a", "liquid", Decimal(1000)),
    )
    profile = s.estimate(entries, (), AS_OF, PARAMS)
    assert profile.totals("liquid")[1] == 0
    rows = s.daily_rows(profile, AS_OF, D(2027, 1, 31))
    assert rows and all(low == 0 for _d, _a, _amt, low, _hi in rows)

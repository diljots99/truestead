from decimal import Decimal

from pfm.forecast.domain import engine
from tests.support.forecast_builders import PARAMS, D, acct, item, snap, spend_history


def SALARY(d: int):
    return item(
        D(2026, 12, d) if d < 40 else D(2027, 1, d - 40),
        "a",
        "in",
        180000,
        source_ref="salary",
        is_salary=True,
    )


def months(r, view):
    return {m.month: m for m in r.disposable if m.view == view}


def committed(day, amount, ref, **kw):
    return item(
        day,
        "a",
        "out",
        amount,
        commitment_class="committed",
        source_kind=kw.pop("kind", "emi"),
        source_ref=ref,
        label=ref,
        **kw,
    )


def test_disposable_income_worked_example_and_each_item_opens_its_source():
    items = [
        item(D(2026, 12, 30), "a", "in", 180000, source_ref="salary"),
        committed(D(2026, 12, 10), 40000, "emi:home"),
        committed(D(2026, 12, 12), 25500, "rent"),
    ]
    r = engine.build_forecast(snap([acct("a", 500000)], items), PARAMS)
    dec = months(r, "actual_month")["2026-12"]
    assert (dec.income, dec.committed, dec.disposable) == (180000, 65500, 114500)
    assert {line.source_ref for line in dec.committed_items} == {"emi:home", "rent"}


def test_annual_premium_in_its_month_and_as_equivalent_every_month_sips_apart():
    items = [
        committed(D(2027, 3, 10), 12000, "premium", kind="obligation", period_months=12),
        item(
            D(2026, 12, 15),
            "a",
            "out",
            5000,
            commitment_class="investing",
            source_kind="sip",
            source_ref="sip:1",
            expense_amount=0,
        ),
        item(D(2026, 12, 30), "a", "in", 100000, source_ref="salary"),
    ]
    r = engine.build_forecast(snap([acct("a", 900000)], items), PARAMS)
    actual, equiv = months(r, "actual_month"), months(r, "monthly_equivalent")
    assert actual["2027-03"].committed == 12000 and actual["2027-02"].committed == 0
    assert equiv["2027-02"].committed == 1000 and equiv["2027-03"].committed == 1000
    assert [line.amount for line in actual["2026-12"].investing] == [5000]
    assert actual["2026-12"].disposable == 100000  # SIPs are not subtracted


def test_month_after_the_last_emi_excludes_it():
    items = [committed(D(2026, 12, 10), 100, "emi:1"), committed(D(2027, 1, 10), 100, "emi:1")]
    r = engine.build_forecast(snap([acct("a", 5000)], items), PARAMS)
    assert months(r, "actual_month")["2027-02"].committed == 0


def test_accrual_savings_excludes_principal_sips_and_card_settlements():
    items = [
        item(D(2026, 12, 30), "a", "in", 100000, source_ref="salary"),
        item(
            D(2026, 12, 10),
            "a",
            "out",
            30000,
            source_kind="emi",
            source_ref="emi",
            expense_amount=8000,
        ),
        item(
            D(2026, 12, 11), "a", "out", 5000, source_kind="sip", source_ref="sip", expense_amount=0
        ),
        item(
            D(2026, 12, 12),
            "a",
            "out",
            20000,
            source_kind="card_bill",
            source_ref="card",
            expense_amount=0,
        ),
    ]
    r = engine.build_forecast(
        snap([acct("a", 900000)], items, spend_entries=spend_history(per_month=10000)), PARAMS
    )
    dec = next(m for m in r.savings if m.month == "2026-12")
    assert dec.income == 100000 and dec.expense == 8000
    assert dec.savings == 100000 - 8000 - dec.everyday
    assert dec.savings_low <= dec.savings <= dec.savings_high


def test_card_spending_counts_when_made():
    entries = (*spend_history(per_month=10000), *spend_history(funding="card", per_month=6000))
    r = engine.build_forecast(snap([acct("a", 900000)], [], spend_entries=entries), PARAMS)
    jan = next(m for m in r.savings if m.month == "2027-01")
    assert jan.everyday == Decimal("16000.00") and jan.savings == -16000
    bank = next(x for x in r.balances if x.account_id == "a" and x.day == D(2027, 1, 31))
    cash_spend = 900000 - bank.expected
    assert cash_spend < 16000 * 2 + 10000  # only liquid spending leaves the bank


def test_year_end_parts_stay_separate_and_boundaries():
    items = [
        item(D(2027, 1, 10), "a", "in", 210000, source_ref="x"),
        item(D(2027, 4, 10), "a", "in", 999, source_ref="y"),
    ]
    r = engine.build_forecast(
        snap([acct("a", 1)], items, actual_savings_ytd=Decimal("420000.00")), PARAMS
    )
    y = r.year_end
    assert y.fy_end == D(2027, 3, 31) and y.actual == Decimal("420000.00")
    assert y.projected == 210000 and y.total == Decimal("630000.00")
    assert y.projected_low <= y.projected <= y.projected_high
    none = engine.build_forecast(snap([acct("a", 1)], items), PARAMS).year_end
    assert none.actual is None and none.total is None


def test_year_end_on_31_march_is_empty_and_on_1_april_starts_new_year():
    items = [item(D(2026, 4, 10), "a", "in", 1000, source_ref="x")]
    mar = engine.build_forecast(
        snap([acct("a", 1)], items, as_of=D(2026, 3, 31), actual_savings_ytd=Decimal(5)), PARAMS
    )
    assert mar.year_end.projected == 0 and mar.year_end.total == 5
    apr = engine.build_forecast(snap([acct("a", 1)], [], as_of=D(2026, 4, 1)), PARAMS)
    assert apr.year_end.fy_end == D(2027, 3, 31)


def test_six_month_position_is_net_worth_plus_projected_savings():
    items = [
        item(D(2026, 12, 30), "a", "in", 100000, source_ref="s"),
        item(D(2027, 7, 30), "a", "in", 5, source_ref="late"),
    ]
    s = snap([acct("a", 10)], items, net_worth=Decimal(1000000), loan_outstanding_6m=Decimal(777))
    r = engine.build_forecast(s, PARAMS)
    p = r.position
    assert p.net_worth == 1100000 and p.liquid_money == 100010 and p.loan_outstanding == 777
    assert p.net_worth_low <= p.net_worth <= p.net_worth_high and p.horizon == D(2027, 6, 2)
    unknown = engine.build_forecast(snap([acct("a", 10)], items), PARAMS).position
    assert unknown.net_worth is None and unknown.net_worth_low is None

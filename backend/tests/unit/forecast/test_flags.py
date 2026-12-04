from decimal import Decimal

from pfm.forecast.domain import engine
from tests.support.forecast_builders import PARAMS, D, acct, item, snap


def run(accounts, items):
    return engine.build_forecast(snap(accounts, items), PARAMS)


EMI = lambda day, amount=32500, acc="a": item(  # noqa: E731
    D(2026, *day),
    acc,
    "out",
    amount,
    source_kind="emi",
    source_ref="emi:home",
    label="Home loan EMI",
)


def test_planted_shortfall_is_flagged_with_cause_and_guidance():
    r = run([acct("a", 28000, name="HDFC"), acct("b", 100000, name="SBI")], [EMI((12, 12))])
    (flag,) = r.flags
    assert (flag.kind, flag.shortfall, flag.lowest_balance, flag.threshold) == (
        "negative",
        4500,
        -4500,
        0,
    )
    assert (flag.cause_label, flag.cause_amount) == ("Home loan EMI", 32500)
    assert flag.first_breach_date == D(2026, 12, 12) and flag.last_breach_date == D(2027, 6, 2)
    assert flag.surplus_accounts == (("b", Decimal(100000)),)
    s = flag.suggestion
    assert s.covered and s.amount == 4500 and s.from_account_id == "b"
    assert s.by_date == D(2026, 12, 11)  # one working day before
    assert "Guidance" in s.text and "₹4,500" in s.text and "bank holiday" in s.text


def test_below_minimum_kind_uses_effective_dated_minimum():
    a = acct("a", 10000, minimums=((D(2026, 1, 1), Decimal(8000)),))
    r = run([a], [item(D(2026, 12, 9), "a", "out", 3000)])
    (flag,) = r.flags
    assert flag.kind == "below_minimum" and flag.threshold == 8000 and flag.shortfall == 1000


def test_salary_window_suppresses_only_a_run_inside_it():
    salary = item(D(2026, 12, 31), "a", "in", 50000, is_salary=True, source_ref="salary")
    out_inside = item(D(2026, 12, 29), "a", "out", 1500, source_ref="x")
    inside = run([acct("a", 1000)], [out_inside, salary])
    assert inside.flags == ()
    out_early = item(D(2026, 12, 20), "a", "out", 1500, source_ref="x")
    early = run([acct("a", 1000)], [out_early, salary])
    assert len(early.flags) == 1 and early.flags[0].first_breach_date == D(2026, 12, 20)


def test_total_positive_but_one_account_negative_still_flags():
    r = run([acct("a", 100), acct("b", 100000)], [item(D(2026, 12, 9), "a", "out", 500)])
    assert [f.account_id for f in r.flags] == ["a"]


def test_no_covering_account_says_so_with_largest_headroom():
    r = run([acct("a", 100), acct("b", 1000)], [item(D(2026, 12, 9), "a", "out", 5000)])
    s = r.flags[0].suggestion
    assert not s.covered and s.from_account_id is None and s.largest_headroom == 1000
    assert "no single account can cover this" in s.text and "₹1,000" in s.text


def test_no_other_account_at_all():
    r = run([acct("a", 100)], [item(D(2026, 12, 9), "a", "out", 5000)])
    assert (
        "no single account" in r.flags[0].suggestion.text
        and r.flags[0].suggestion.largest_headroom == 0
    )


def test_starting_negative_has_no_cause_and_suggestion_not_before_tomorrow():
    r = run([acct("a", -50), acct("b", 1000)], [])
    f = r.flags[0]
    assert f.cause_label == "Opening balance" and f.cause_source_ref == ""
    assert f.suggestion.by_date == D(2026, 12, 3)


def test_two_flags_never_rely_on_the_same_headroom():
    r = run(
        [acct("a", 0), acct("c", 0), acct("b", 1500)],
        [
            item(D(2026, 12, 9), "a", "out", 1000, source_ref="p"),
            item(D(2026, 12, 10), "c", "out", 1000, source_ref="q"),
        ],
    )
    first, second = sorted(r.flags, key=lambda f: f.first_breach_date)
    assert first.suggestion.covered and not second.suggestion.covered


def test_donor_must_stay_above_its_threshold_on_its_low_line():
    donor = acct("b", 5000, minimums=((D(2026, 1, 1), Decimal(1000)),))
    r = run([acct("a", 0), donor], [item(D(2026, 12, 9), "a", "out", 4500)])
    assert not r.flags[0].suggestion.covered  # only 4,000 of headroom above its minimum


def test_different_currency_account_is_not_a_donor():
    r = run(
        [acct("a", 0), acct("u", 100000, currency="USD", rate_to_inr=Decimal(83))],
        [item(D(2026, 12, 9), "a", "out", 10)],
    )
    assert not r.flags[0].suggestion.covered and r.flags[0].surplus_accounts == ()

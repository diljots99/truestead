import datetime as dt
from decimal import Decimal

from pfm.insurance.domain import alerts as a
from pfm.insurance.domain import premiums as pr

D = dt.date


GRACE = D(2027, 1, 14)


def due(paid=False, grace=GRACE, skipped=False):
    return a.DueState("pol", "due1", D(2026, 12, 15), grace, paid, skipped)


def kinds(today, **kw):
    return [x.type for x in a.plan_due_alerts(due(**kw), today)]


def test_before_due_nothing():
    assert kinds(D(2026, 12, 14)) == []


def test_alert_on_due_date_and_urgent_window():
    assert kinds(D(2026, 12, 15)) == ["premium_unmatched"]
    assert kinds(D(2027, 1, 6)) == ["premium_unmatched"]
    assert kinds(D(2027, 1, 7)) == ["premium_unmatched", "lapse_risk_urgent"]  # grace end - 7
    assert kinds(D(2027, 1, 15)) == ["premium_unmatched", "may_have_lapsed"]


def test_short_grace_urgent_replaces():
    assert kinds(D(2026, 12, 15), grace=D(2026, 12, 20)) == [
        "premium_unmatched",
        "lapse_risk_urgent",
    ]


def test_no_grace_recorded():
    assert kinds(D(2027, 3, 1), grace=None) == ["premium_unmatched"]


def test_paid_or_skipped_none():
    assert kinds(D(2027, 3, 1), paid=True) == []
    assert kinds(D(2027, 3, 1), skipped=True) == []


def test_dedupe_key_and_no_number_or_amount():
    alert = a.plan_due_alerts(due(), D(2026, 12, 15))[0]
    assert alert.dedupe_key == "pol:due1:premium_unmatched"
    assert set(alert.__dataclass_fields__) == {"type", "dedupe_key", "policy_id", "due_date"}


def test_renewal_alerts():
    r = D(2027, 1, 20)

    def got(today, **kw):
        return [
            x.type for x in a.plan_renewal_alerts(policy_id="p", renewal_date=r, today=today, **kw)
        ]

    assert got(D(2026, 12, 1)) == []
    assert got(D(2026, 12, 21)) == ["renewal_30"]
    assert got(D(2027, 1, 13)) == ["renewal_30", "renewal_7"]
    assert got(D(2027, 1, 21)) == []
    assert got(D(2027, 1, 13), renewed=True) == [] and got(D(2027, 1, 13), closed=True) == []
    assert a.plan_renewal_alerts(policy_id="p", renewal_date=None, today=r) == []


def test_generate_dues():
    yearly = pr.generate_dues(
        frequency="yearly",
        first_due=D(2026, 12, 15),
        amount=Decimal("100"),
        term_end=D(2029, 12, 14),
        grace_days=30,
    )
    assert [d.due_date for d in yearly] == [D(2026, 12, 15), D(2027, 12, 15), D(2028, 12, 15)]
    assert yearly[0].grace_end_date == D(2027, 1, 14) and yearly[0].period_label == "2026-27"
    monthly = pr.generate_dues(
        frequency="monthly",
        first_due=D(2026, 1, 31),
        amount=Decimal("1"),
        term_end=None,
        grace_days=None,
    )
    assert len(monthly) == 12 and monthly[1].due_date == D(2026, 2, 28)
    assert monthly[0].grace_end_date is None
    single = pr.generate_dues(
        frequency="single",
        first_due=D(2026, 5, 1),
        amount=Decimal("9"),
        term_end=None,
        grace_days=15,
    )
    assert [d.due_date for d in single] == [D(2026, 5, 1)] and single[0].period_label == "2026-27"
    paying = pr.generate_dues(
        frequency="yearly",
        first_due=D(2026, 5, 1),
        amount=Decimal("9"),
        term_end=D(2056, 4, 30),
        grace_days=30,
        premium_paying_years=3,
    )
    assert len(paying) == 3
    after_end = pr.generate_dues(
        frequency="yearly",
        first_due=D(2026, 5, 1),
        amount=Decimal("9"),
        term_end=D(2026, 1, 1),
        grace_days=None,
    )
    assert len(after_end) == 1  # never an empty schedule
    assert pr.period_label(D(2027, 2, 1)) == "2026-27"


def test_generate_dues_errors():
    import pytest

    from pfm.insurance.domain.types import RuleError

    with pytest.raises(RuleError):
        pr.generate_dues(
            frequency="yearly",
            first_due=D(2026, 1, 1),
            amount=Decimal("-1"),
            term_end=None,
            grace_days=None,
        )
    with pytest.raises(RuleError):
        pr.generate_dues(
            frequency="weekly",
            first_due=D(2026, 1, 1),
            amount=Decimal("1"),
            term_end=None,
            grace_days=None,
        )

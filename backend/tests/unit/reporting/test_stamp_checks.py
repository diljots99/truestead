import datetime as dt
from decimal import Decimal as D

import pytest

from pfm.reporting.domain import checks
from pfm.reporting.domain.model import Check
from pfm.reporting.domain.periods import Period, PeriodKind, resolve
from pfm.reporting.domain.stamp import build_stamp, data_state, months_for, result_hash

d = dt.date


def test_data_state_rule():
    assert data_state(True, ["2026-10"], {"2026-10"}) == "final"
    assert data_state(True, ["2026-10", "2026-11"], {"2026-10"}) == "provisional"
    assert data_state(False, ["2026-10"], {"2026-10"}) == "provisional"
    assert data_state(True, [], set()) == "provisional"


def test_stamp_flags_and_hash():
    p = resolve("month", d(2026, 10, 1))
    now = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)
    s = build_stamp(
        now=now,
        today=d(2026, 12, 1),
        periods=[p],
        locking_on=True,
        locked={"2026-10"},
        incomplete=True,
        valuation_dates={"x": 1},
        result={"a": 1},
        checks=[],
    )
    assert s.data_state == "final" and not s.to_date and s.incomplete
    assert s.result_hash == result_hash({"a": 1}, [])
    assert s.to_json()["data_state"] == "final"
    open_ = build_stamp(
        now=now,
        today=d(2026, 10, 5),
        periods=[p],
        locking_on=False,
        locked=set(),
        incomplete=False,
        valuation_dates={},
        result={},
        checks=[],
    )
    assert open_.to_date and open_.data_state == "provisional"


def test_months_for_dedupes():
    a = Period(PeriodKind.CUSTOM, d(2026, 1, 1), d(2026, 2, 10))
    b = Period(PeriodKind.CUSTOM, d(2026, 2, 1), d(2026, 3, 1))
    assert months_for([a, b]) == ["2026-01", "2026-02", "2026-03"]


def test_compare_and_registry():
    assert checks.compare("x", D("1.00"), D("1.004")).ok
    assert not checks.compare("x", D("1.00"), D("1.01")).ok
    unknown = checks.compare("x", None, D(1))
    assert not unknown.ok and unknown.difference is None
    assert checks.compare("x", D(1), D(3)).difference == D(2)
    assert "cash_flow_ties" in checks.registered()
    with pytest.raises(ValueError, match="already"):
        checks.register("cash_flow_ties")(lambda: None)


def test_every_registered_check():
    assert checks.run("net_worth_equation", D(10), D(4), D(6)).ok
    assert not checks.run("net_worth_equation", None, D(4), D(6)).ok
    assert checks.run("net_worth_movement", D(5), D(5)).ok
    assert checks.run("cash_flow_ties", D(5), D(5)).ok
    assert checks.run("trial_balance_nets", D(5), D(5)).ok
    assert checks.run("schedule_ties", "loans", D(5), D(5)).name == "schedule_ties:loans"
    assert checks.run("monthly_sums", D(5), D(5)).ok
    assert checks.run("locked_regeneration", "a", "a").ok
    assert not checks.run("locked_regeneration", "a", "b").ok
    out = checks.run_all([("trial_balance_nets", (D(1), D(1)))])
    assert isinstance(out[0], Check)
    assert out[0].to_json()["ok"] is True

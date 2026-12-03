import datetime as dt
from decimal import Decimal as D

import pytest

from pfm.reporting.domain import classes, differences
from pfm.reporting.domain import sharing_rules as r
from pfm.reporting.domain.stamp import canonical_json

d = dt.datetime
NOW = d(2026, 12, 1, tzinfo=dt.UTC)


def result(values, key="cat:1", kind="income_expense"):
    return {
        "kind": kind,
        "sections": [{"lines": [{"key": key, "label": "Food", "values": values}]}],
    }


def test_identical_and_changed_lines_name_the_entries():
    a, b = result(["100.00", "5.00"]), result(["120.00", "5.00"])
    same = differences.diff(a, a, {}, {})
    assert same.identical and same.to_json()["identical"]
    out = differences.diff(
        a, b, {"income_expense/cat:1": ["e1", "e2"]}, {"income_expense/cat:1": ["e2", "e3"]}
    )
    assert not out.identical
    change = out.changed[0]
    assert (change.before, change.after, change.column) == ("100.00", "120.00", 0)
    assert change.added_entries == ["e3"] and change.removed_entries == ["e1"]
    assert out.to_json()["changed"][0]["key"] == "income_expense/cat:1"


def test_added_and_removed_lines_and_pack_results():
    a = {"statements": [result(["1.00"], "x")]}
    b = {"statements": [result(["1.00"], "y")]}
    out = differences.diff(a, b, {}, {})
    assert out.added_lines == ["income_expense/y"] and out.removed_lines == ["income_expense/x"]
    short = differences.diff(result(["1"]), result(["2"]), {"cat:1": ["e1"]}, {"cat:1": ["e2"]})
    assert short.changed[0].removed_entries == ["e1"]


def test_link_expiry_rules():
    assert r.link_expiry(NOW, None) == NOW + dt.timedelta(days=7)
    assert r.link_expiry(NOW, NOW + dt.timedelta(days=30)) == NOW + dt.timedelta(days=30)
    with pytest.raises(r.RuleError):
        r.link_expiry(NOW, NOW + dt.timedelta(days=31))
    with pytest.raises(r.RuleError):
        r.link_expiry(NOW, NOW)


def test_password_and_download_rules():
    r.check_password("x" * 12)
    with pytest.raises(r.RuleError):
        r.check_password("short")
    assert r.check_max_downloads(None) is None and r.check_max_downloads(3) == 3
    with pytest.raises(r.RuleError):
        r.check_max_downloads(0)


def test_link_status_derivation():
    def st(**kw):
        base = {
            "revoked": False,
            "removed": False,
            "expires_at": NOW + dt.timedelta(days=1),
            "max_downloads": 2,
            "download_count": 0,
        }
        return r.LinkState(**{**base, **kw})

    assert r.link_status(st(), NOW) == "active"
    assert r.link_status(st(download_count=2), NOW) == "exhausted"
    assert r.link_status(st(max_downloads=None, download_count=99), NOW) == "active"
    assert r.link_status(st(expires_at=NOW), NOW) == "expired"
    assert r.link_status(st(revoked=True), NOW) == "revoked"
    assert r.link_status(st(revoked=True, removed=True), NOW) == "removed"


def test_grant_status_and_fit():
    assert r.grant_status("active", NOW, NOW) == "expired"
    assert r.grant_status("active", NOW + dt.timedelta(days=1), NOW) == "active"
    assert r.grant_status("revoked", NOW, NOW) == "revoked"
    assert r.grant_status("invited", NOW, NOW) == "invited"
    day = dt.date
    periods = [(day(2026, 4, 1), day(2027, 3, 31))]
    assert r.export_fits_grant(
        day(2026, 4, 1), day(2027, 3, 31), "annual_pack", periods, ["annual_pack"]
    )
    assert not r.export_fits_grant(
        day(2026, 4, 1), day(2027, 4, 1), "annual_pack", periods, ["annual_pack"]
    )
    assert not r.export_fits_grant(
        day(2026, 5, 1), day(2026, 6, 1), "cash_flow", periods, ["annual_pack"]
    )


def test_reauth_window_boundaries():
    t = NOW
    assert r.reauth_ok(t - dt.timedelta(seconds=299), t, 300)
    assert r.reauth_ok(t - dt.timedelta(seconds=300), t, 300)
    assert not r.reauth_ok(t - dt.timedelta(seconds=301), t, 300)
    assert not r.reauth_ok(t + dt.timedelta(seconds=1), t, 300)


def test_canonical_zero_and_fallback_class():
    assert canonical_json({"a": D(0), "b": (D("1.50"),)}) == '{"a":"0","b":["1.5"]}'
    assert classes.fallback_class("asset") is classes.ReportClass.OTHER_ASSET

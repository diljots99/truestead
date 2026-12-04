import dataclasses
from decimal import Decimal

from pfm.forecast.domain import engine
from pfm.forecast.domain import scenarios as sc
from pfm.forecast.domain.model import snapshot_hash
from tests.support.forecast_builders import PARAMS, D, acct, item, snap


def SIP(day: int):
    return item(
        day,
        "a",
        "out",
        5000,
        source_kind="sip",
        source_ref="sip:1",
        commitment_class="investing",
        expense_amount=0,
        label="SIP",
    )


def base_snapshot():
    return snap(
        [acct("a", 100000)],
        [
            SIP(D(2026, 12, 10)),
            SIP(D(2027, 1, 10)),
            SIP(D(2027, 2, 10)),
            item(D(2026, 12, 30), "a", "in", 90000, source_ref="salary", income_amount=90000),
        ],
    )


def test_pause_a_source_only_in_the_scenario_and_base_unchanged():
    base = base_snapshot()
    before = snapshot_hash(base, PARAMS)
    new, missing = sc.apply_overlay(
        base, [], [sc.Override("o1", "pause_source", "sip:1", D(2027, 1, 1), D(2027, 1, 31))]
    )
    assert missing == () and snapshot_hash(base, PARAMS) == before
    assert [i.date for i in new.items if i.source_ref == "sip:1"] == [
        D(2026, 12, 10),
        D(2027, 2, 10),
    ]


def test_add_one_off_change_amount_shift_date_and_change_income():
    base = base_snapshot()
    extra = item(D(2026, 12, 20), "a", "out", 70000, source_ref="car", source_kind="owner_planned")
    new, _ = sc.apply_overlay(
        base,
        [extra],
        [
            sc.Override("1", "change_amount", "sip:1", D(2027, 1, 1), None, Decimal(8000)),
            sc.Override("2", "shift_date", "salary", D(2026, 12, 1), None, None, 5),
            sc.Override("3", "change_income", "salary", D(2027, 1, 1), None, Decimal(1)),
            sc.Override("4", "change_amount", "sip:1", D(2030, 1, 1), None, None),
        ],
    )
    sips = [i for i in new.items if i.source_ref == "sip:1"]
    assert [i.amount for i in sips] == [5000, 8000, 8000]
    assert sips[1].low == 8000 and sips[1].high == 8000
    assert next(i for i in new.items if i.source_ref == "salary").date == D(2027, 1, 4)
    assert extra in new.items
    zero = dataclasses.replace(base.items[0], amount=Decimal(0))
    assert sc._rescale(zero, Decimal(5)).expense_amount == 0


def test_override_whose_source_vanished_is_reported_not_applied():
    base = base_snapshot()
    new, missing = sc.apply_overlay(
        base, [], [sc.Override("gone", "pause_source", "emi:x", D(2026, 12, 1))]
    )
    assert missing == ("gone",) and new.items == base.items


def test_compare_lists_horizon_and_day_differences_and_new_flags():
    base = base_snapshot()
    big = item(D(2026, 12, 15), "a", "out", 300000, source_ref="car", source_kind="owner_planned")
    scen, _ = sc.apply_overlay(base, [big], [])
    a, b = engine.build_forecast(base, PARAMS), engine.build_forecast(scen, PARAMS)
    diff = sc.compare(a, b)
    assert all(h["difference"] == -300000 for h in diff["horizons"])
    assert diff["days"][0]["day"] == D(2026, 12, 15)
    assert [f.account_id for f in diff["new_flags"]] == ["a"] and diff["cleared_flags"] == []
    back = sc.compare(b, a)
    assert back["new_flags"] == [] and len(back["cleared_flags"]) == 1
    assert sc.horizon_map(a)["d30"].key == "d30"

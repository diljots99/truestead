import dataclasses
import json
from decimal import Decimal

import pytest

from pfm.forecast.domain import model as m
from tests.support.forecast_builders import AS_OF, PARAMS, D, acct, item, snap, spend_history


def _snapshot():
    return snap(
        [acct("b", 100, minimums=((D(2026, 1, 1), Decimal(5)),)), acct("a", 200)],
        [item(D(2026, 12, 10), "a", "out", 50), item(D(2026, 12, 5), "b", "in", 10)],
        spend_entries=spend_history(),
        included_outliers=("z", "y"),
        not_tracked=("loans", "cards"),
        net_worth=Decimal(1),
    )


def test_hash_is_stable_under_reordering():
    s = _snapshot()
    shuffled = dataclasses.replace(
        s,
        accounts=tuple(reversed(s.accounts)),
        items=tuple(reversed(s.items)),
        spend_entries=tuple(reversed(s.spend_entries)),
        included_outliers=tuple(reversed(s.included_outliers)),
        not_tracked=tuple(reversed(s.not_tracked)),
    )
    assert m.snapshot_hash(s, PARAMS) == m.snapshot_hash(shuffled, PARAMS)
    assert len(m.snapshot_hash(s, PARAMS)) == 64


def test_hash_changes_with_any_input():
    s = _snapshot()
    base = m.snapshot_hash(s, PARAMS)
    other = dataclasses.replace(s, net_worth=Decimal(2))
    assert m.snapshot_hash(other, PARAMS) != base
    assert m.snapshot_hash(s, dataclasses.replace(PARAMS, stale_days=40)) != base


def test_money_serialised_as_decimal_strings_and_floats_rejected():
    plain = json.loads(m.canonical_json(_snapshot(), PARAMS))
    assert plain["snapshot"]["accounts"][0]["balance"] == "200"
    with pytest.raises(TypeError):
        m.to_plain(1.5)
    with pytest.raises(TypeError):
        m.to_plain(object())


def test_snapshot_round_trips_through_plain_data():
    s = _snapshot()
    plain = json.loads(m.canonical_json(s, PARAMS))
    back, params = m.snapshot_from_plain(plain)
    assert params == PARAMS
    assert m.snapshot_hash(back, params) == m.snapshot_hash(s, PARAMS)
    assert back.as_of == AS_OF


def test_minimum_is_effective_dated_and_amount_bounds():
    a = acct("a", 1, minimums=((D(2026, 1, 1), Decimal(5)), (D(2026, 12, 10), Decimal(9))))
    assert a.minimum_on(D(2025, 1, 1)) == 0
    assert a.minimum_on(D(2026, 12, 9)) == 5
    assert a.minimum_on(D(2026, 12, 10)) == 9
    it = item(D(2026, 12, 3), "a", "out", 10, low=8)
    assert (it.low_amount(), it.high_amount()) == (8, 10)
    assert m.q2(Decimal("1.005")) == Decimal("1.01")

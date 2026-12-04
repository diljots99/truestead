"""Engine invariants (research R18): identity, determinism, ordering, flags, fixes, scenarios."""

from __future__ import annotations

import dataclasses
import datetime as dt

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pfm.forecast.domain import engine, scenarios
from pfm.forecast.domain.model import (
    Result,
    result_json,
    snapshot_hash,
    to_plain,
)
from tests.support.forecast_builders import AS_OF, PARAMS, acct, item, snap

pytestmark = pytest.mark.property

ACCOUNTS = ("a", "b", "c")


@st.composite
def snapshots(draw):
    n = draw(st.integers(1, 3))
    accounts = [acct(ACCOUNTS[i], draw(st.integers(0, 60000))) for i in range(n)]
    items = []
    for k in range(draw(st.integers(0, 8))):
        amount = draw(st.integers(1, 60000))
        spread = draw(st.integers(0, 30))
        items.append(
            item(
                AS_OF + dt.timedelta(days=draw(st.integers(1, 200))),
                ACCOUNTS[draw(st.integers(0, n - 1))],
                draw(st.sampled_from(["in", "out"])),
                amount,
                source_ref=f"s{k}",
                low=amount * (100 - spread) // 100,
                high=amount * (100 + spread) // 100,
                exactness="estimated" if spread else "exact",
            )
        )
    return snap(accounts, items)


def accounts_series(result: Result, account_id: str) -> list:
    return [r for r in result.balances if r.series == "account" and r.account_id == account_id]


@given(snapshots())
def test_balance_identity_determinism_ordering_and_no_float(s):
    result = engine.build_forecast(s, PARAMS)
    assert result_json(result) == result_json(engine.build_forecast(s, PARAMS))
    for account in s.accounts:
        rows = accounts_series(result, account.id)
        for row in rows:
            moved = sum(
                (i.amount if i.direction == "in" else -i.amount)
                for i in result.items
                if i.account_id == account.id and i.item_date <= row.day
            )
            assert row.expected == account.balance + moved
            assert row.low <= row.expected <= row.high
        widths = [r.high - r.low for r in rows]
        assert widths == sorted(widths)
    assert not any(isinstance(v, float) for v in _walk(to_plain(result)))


def _walk(value):
    if isinstance(value, dict):
        for v in value.values():
            yield from _walk(v)
    elif isinstance(value, list):
        for v in value:
            yield from _walk(v)
    else:
        yield value


@given(snapshots())
def test_flag_completeness_and_fix_validity(s):
    result = engine.build_forecast(s, PARAMS)
    daily_end = dt.date(2027, 6, 2)
    flagged = {
        (f.account_id, d)
        for f in result.flags
        for d in (
            f.first_breach_date + dt.timedelta(days=n)
            for n in range((f.last_breach_date - f.first_breach_date).days + 1)
        )
    }
    for account in s.accounts:
        for row in accounts_series(result, account.id):
            breach = row.day <= daily_end and row.granularity == "day" and row.expected < 0
            assert breach == ((account.id, row.day) in flagged)
    if not result.flags:
        return
    moves = []
    for f in result.flags:
        if f.suggestion and f.suggestion.covered:
            moves.append(
                item(
                    f.suggestion.by_date,
                    f.account_id,
                    "in",
                    f.suggestion.amount,
                    source_ref=f"fix-in-{f.account_id}-{f.first_breach_date}",
                    income_amount=0,
                )
            )
            moves.append(
                item(
                    f.suggestion.by_date,
                    f.suggestion.from_account_id,
                    "out",
                    f.suggestion.amount,
                    source_ref=f"fix-out-{f.account_id}-{f.first_breach_date}",
                    expense_amount=0,
                )
            )
    fixed = engine.build_forecast(dataclasses.replace(s, items=(*s.items, *moves)), PARAMS)
    after = {(f.account_id, f.first_breach_date) for f in fixed.flags}
    for f in result.flags:
        if f.suggestion and f.suggestion.covered:
            assert (f.account_id, f.first_breach_date) not in after
    before_accounts = {f.account_id for f in result.flags}
    assert {f.account_id for f in fixed.flags} <= before_accounts


@given(snapshots(), st.integers(1, 40))
def test_building_a_scenario_leaves_the_base_unchanged(s, extra):
    before_hash = snapshot_hash(s, PARAMS)
    before = result_json(engine.build_forecast(s, PARAMS))
    added = item(
        AS_OF + dt.timedelta(days=extra), s.accounts[0].id, "out", 777, source_ref="whatif"
    )
    refs = [i.source_ref for i in s.items][:1]
    overrides = [scenarios.Override("o", "pause_source", r, AS_OF) for r in refs]
    scenario, _ = scenarios.apply_overlay(s, [added], overrides)
    engine.build_forecast(scenario, PARAMS)
    assert snapshot_hash(s, PARAMS) == before_hash
    assert result_json(engine.build_forecast(s, PARAMS)) == before

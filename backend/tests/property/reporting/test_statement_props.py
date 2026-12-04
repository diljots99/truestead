"""Invariants of the statements for any balanced set of entries (research R16)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal as D

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from pfm.reporting.domain import (
    balance_sheet,
    cash_flow,
    income_expense,
    net_worth_movement,
    trial_balance,
)
from pfm.reporting.domain.model import Comparison, ReportParams, ReportType, Scope
from pfm.reporting.domain.periods import resolve
from pfm.reporting.domain.ports import CategoryNode, EquityPosting, FlowRow, LegRow, TrialRow
from pfm.reporting.domain.views import my_part
from tests.unit.reporting import scenario as sc
from tests.unit.reporting.fakes import FakeLedger, make_facts, uid

pytestmark = pytest.mark.property
d = dt.date
ACCOUNTS = sc.accounts()
BY_ID = {a.id: a for a in ACCOUNTS}
OCT, NOV = resolve("month", d(2026, 10, 1)), resolve("month", d(2026, 11, 1))
CATS = [
    CategoryNode(sc.SAL, "Salary", None, "income"),
    CategoryNode(sc.FOOD, "Food", None, "expense"),
]

amount = st.decimals(min_value=D("0.01"), max_value=D("500000"), places=2)
entry_strategy = st.tuples(
    st.sampled_from(sc.accounts()).map(lambda a: a.id),
    st.sampled_from(sc.accounts()).map(lambda a: a.id),
    st.sampled_from(sc.accounts()).map(lambda a: a.id),
    amount,
    amount,
    st.integers(min_value=0, max_value=60),
)


def build(entries):
    legs, flows, equity = [], [], []
    for n, (a, b, c, x, y, offset) in enumerate(entries):
        day = d(2026, 10, 1) + dt.timedelta(days=offset)
        eid = uid(5000 + n)
        items = [(a, x), (b, -y)]
        items.append((c, y - x))
        for account, net in items:
            legs.append(LegRow(eid, account, day, net))
        for account, net in items:
            info = BY_ID[account]
            if info.ledger_type == "income":
                flows.append(FlowRow(sc.SAL, _carrier(items), day, -net, eid))
            elif info.ledger_type == "expense":
                flows.append(FlowRow(sc.FOOD, _carrier(items), day, net, eid))
            elif info.ledger_type == "equity" and OCT.start <= day <= NOV.end:
                equity.append((day, net))
    return legs, flows, equity


def _carrier(items):
    for account, _ in items:
        if BY_ID[account].ledger_type in ("asset", "liability"):
            return account
    return None


def facts_for(entries, period):
    legs, flows, equity = build(entries)
    in_period = sum((-net for day, net in equity if period.start <= day <= period.end), D(0))
    ledger = FakeLedger(
        nodes=CATS,
        flow_rows=flows,
        leg_rows=legs,
        equity=[EquityPosting(sc.EQ, "Opening balance equity", in_period)] if in_period else [],
    )
    return make_facts(ledger, ACCOUNTS)


@settings(max_examples=60, suppress_health_check=[HealthCheck.too_slow], deadline=None)
@given(st.lists(entry_strategy, max_size=12))
def test_net_savings_is_income_minus_expenses(entries):
    f = facts_for(entries, NOV)
    s = income_expense.build(ReportParams(ReportType.INCOME_EXPENSE, NOV), f)
    assert s.totals["net_savings"][0] == s.totals["income"][0] - s.totals["expenses"][0]
    assert not any("acct" in ln.key for sec in s.sections for ln in sec.lines)


@settings(max_examples=60, suppress_health_check=[HealthCheck.too_slow], deadline=None)
@given(st.lists(entry_strategy, max_size=12))
def test_monthly_columns_sum_to_the_period(entries):
    f = facts_for(entries, NOV)
    quarter = resolve("custom", start=d(2026, 10, 1), end=d(2026, 12, 31))
    s = income_expense.build(
        ReportParams(ReportType.INCOME_EXPENSE, quarter, comparison=Comparison.MONTHLY), f
    )
    assert s.checks[0].ok
    for sec in s.sections:
        for ln in sec.lines:
            assert sum(ln.values[:-1], D(0)) == ln.values[-1]


@settings(max_examples=60, suppress_health_check=[HealthCheck.too_slow], deadline=None)
@given(st.lists(entry_strategy, max_size=12))
def test_net_worth_equation_and_movement_tie(entries):
    f = facts_for(entries, NOV)
    params = ReportParams(ReportType.BALANCE_SHEET, NOV)
    bs = balance_sheet.build(params, f)
    assert all(c.ok for c in bs.checks)
    mv = net_worth_movement.build(params, f)
    assert mv.checks[0].ok, mv.checks[0]


@settings(max_examples=60, suppress_health_check=[HealthCheck.too_slow], deadline=None)
@given(st.lists(entry_strategy, min_size=1, max_size=12))
def test_cash_flow_sections_total_the_change_in_cash(entries):
    f = facts_for(entries, NOV)
    s = cash_flow.build(ReportParams(ReportType.CASH_FLOW, NOV), f)
    assert s.checks[0].ok


@settings(max_examples=40, suppress_health_check=[HealthCheck.too_slow], deadline=None)
@given(st.lists(entry_strategy, min_size=1, max_size=12))
def test_a_missing_leg_makes_the_cash_flow_check_fail_visibly(entries):
    legs, _, _ = build(entries)
    cash_in_nov = [
        leg
        for leg in legs
        if leg.ledger_account_id == sc.BANK
        and NOV.start <= leg.on <= NOV.end
        and leg.net_debit != 0
    ]
    if not cash_in_nov:
        return
    victim = cash_in_nov[0]
    # remove the cash leg's counter leg from one entry: sections shift, change in cash stays
    others = [
        leg
        for leg in legs
        if leg.entry_id == victim.entry_id
        and leg is not victim
        and leg.ledger_account_id != sc.BANK
    ]
    if not others:
        return
    cut = others[0]
    ledger = FakeLedger(nodes=CATS, leg_rows=[leg for leg in legs if leg is not cut])
    s = cash_flow.build(ReportParams(ReportType.CASH_FLOW, NOV), make_facts(ledger, ACCOUNTS))
    assert s.checks[0].ok == (cut.net_debit == 0)


@settings(max_examples=60, suppress_health_check=[HealthCheck.too_slow], deadline=None)
@given(
    st.lists(st.tuples(st.sampled_from([a.id for a in sc.accounts()]), amount, amount), max_size=10)
)
def test_trial_balance_nets(rows):
    trial = [TrialRow(a, "x", "asset", x, D(0)) for a, x, _ in rows] + [
        TrialRow(uid(99), "y", "equity", D(0), sum((x for _, x, _ in rows), D(0)))
    ]
    f = make_facts(FakeLedger(trial=trial), [])
    s = trial_balance.build(ReportParams(ReportType.TRIAL_BALANCE, NOV), f)
    assert all(c.ok for c in s.checks)


@settings(max_examples=100, deadline=None)
@given(
    st.decimals(min_value=D("-100000"), max_value=D("100000"), places=2),
    st.lists(st.integers(min_value=1, max_value=100), min_size=1, max_size=5),
)
def test_allocation_loses_no_paisa(total, weights):
    people = [uid(500 + i) for i in range(len(weights))]
    signature = tuple(
        sorted(zip(people, (D(w) for w in weights), strict=True), key=lambda p: str(p[0]))
    )
    parts = sum((my_part(total, signature, person) for person in people), D(0))
    assert parts == total
    assert my_part(total, signature, uid(9999)) == 0
    _ = Scope

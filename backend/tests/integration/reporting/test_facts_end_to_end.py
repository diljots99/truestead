"""Reports built from real postings through the adapters (T026, T047)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal as D
from typing import Any

import pytest

from pfm.reporting.application import reports
from pfm.reporting.domain.model import ReportParams, ReportType, Scope
from pfm.reporting.domain.periods import resolve

pytestmark = pytest.mark.django_db
d = dt.date
NOV = resolve("month", d(2026, 11, 1))


def run(actor: Any, kind: ReportType, **kw: Any) -> Any:
    kw.setdefault("period", NOV)
    return reports.run(actor, ReportParams(kind, **kw))


def lines(statement: Any) -> dict[str, Any]:
    return {ln.label: ln.values for s in statement.sections for ln in s.lines}


def test_income_expense_from_the_ledger(actor: Any, book: Any) -> None:
    out = run(actor, ReportType.INCOME_EXPENSE)
    st = out.statements[0]
    assert st.totals["income"] == (D("100000.00"),)
    assert st.totals["expenses"] == (D("14000.00"),)  # the transfer adds nothing
    assert st.totals["net_savings"] == (D("86000.00"),)
    assert out.stamp.data_state == "provisional"
    labels = lines(st)
    assert "Uncategorised expense" in labels and "Uncategorised income" in labels


def test_balance_sheet_and_movement_tie(actor: Any, book: Any) -> None:
    out = run(actor, ReportType.BALANCE_SHEET)
    bs, movement = out.statements
    # HDFC 50,000 + 100,000 - 12,000 - 5,000 = 133,000; SBI 1,000 - 2,000 + 5,000 = 4,000
    assert bs.totals["assets"] == (D("137000.00"),)
    assert bs.totals["net_worth"] == (D("137000.00"),)
    assert all(c.ok for c in out.checks), [c for c in out.checks if not c.ok]
    assert movement.totals["opening"] == (D("51000.00"),)
    assert movement.totals["closing"] == (D("137000.00"),)


def test_cash_flow_ties_and_trial_balance_nets(actor: Any, book: Any) -> None:
    cash = run(actor, ReportType.CASH_FLOW)
    assert cash.statements[0].totals["change_in_cash"] == (D("86000.00"),)
    assert all(c.ok for c in cash.checks)
    trial = run(actor, ReportType.TRIAL_BALANCE)
    assert all(c.ok for c in trial.checks)
    assert any(ln.label == "HDFC Savings" for s in trial.statements[0].sections for ln in s.lines)


def test_annual_pack_and_member_scope(actor: Any, book: Any, folks: dict[str, Any]) -> None:
    pack = run(actor, ReportType.ANNUAL_PACK, period=resolve("fy", d(2026, 4, 1)))
    assert all(c.ok for c in pack.checks), [c for c in pack.checks if not c.ok]
    mine = run(actor, ReportType.INCOME_EXPENSE, scope=Scope("member", folks["owner"]))
    assert mine.statements[0].totals["net_savings"] == (D("86000.00"),)  # the owner holds both
    spouse = run(actor, ReportType.INCOME_EXPENSE, scope=Scope("member", folks["spouse"]))
    assert spouse.statements[0].totals["net_savings"] == (D(0),)

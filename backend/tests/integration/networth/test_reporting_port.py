"""T010: the ledger reporting port on real PostgreSQL."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from pfm.ledger.application import reporting_port as port
from pfm.ledger.infrastructure.models import Period
from tests.support.networth import post_entry

pytestmark = pytest.mark.django_db
D = dt.date


def test_period_totals_group_by_month_kind_and_cash_account(accounts: dict[str, Any]) -> None:
    post_entry(
        D(2026, 10, 5),
        [(accounts["income"], "C", "100000"), (accounts["hdfc"], "D", "100000")],
        kind="income",
    )
    post_entry(
        D(2026, 10, 9), [(accounts["expenses"], "D", "30000"), (accounts["hdfc"], "C", "30000")]
    )
    post_entry(
        D(2026, 11, 2), [(accounts["expenses"], "D", "500"), (accounts["icici"], "C", "500")]
    )
    # a transfer touches no income or expense account
    post_entry(
        D(2026, 11, 3),
        [(accounts["icici"], "D", "500"), (accounts["hdfc"], "C", "500")],
        kind="transfer",
    )
    rows = port.period_totals(D(2026, 10, 1), D(2026, 11, 30))
    got = {(r.month, r.kind, r.cash_account_id): r.amount for r in rows}
    assert got[("2026-10", "income", accounts["hdfc"].id)] == Decimal("100000")
    assert got[("2026-10", "expense", accounts["hdfc"].id)] == Decimal("30000")
    assert got[("2026-11", "expense", accounts["icici"].id)] == Decimal("500")
    assert len(rows) == 3
    assert all(r.uncategorised for r in rows)


def test_split_across_two_cash_accounts_is_pro_rata(accounts: dict[str, Any]) -> None:
    post_entry(
        D(2026, 11, 2),
        [
            (accounts["expenses"], "D", "1000"),
            (accounts["hdfc"], "C", "250"),
            (accounts["icici"], "C", "750"),
        ],
    )
    rows = port.period_totals(D(2026, 11, 1), D(2026, 11, 30))
    assert {r.cash_account_id: r.amount for r in rows} == {
        accounts["hdfc"].id: Decimal("250"),
        accounts["icici"].id: Decimal("750"),
    }


def test_entry_with_no_cash_side_has_no_account(accounts: dict[str, Any]) -> None:
    post_entry(D(2026, 11, 2), [(accounts["expenses"], "D", "10"), (accounts["equity"], "C", "10")])
    (row,) = port.period_totals(D(2026, 11, 1), D(2026, 11, 30))
    assert row.cash_account_id is None and row.amount == Decimal("10")


def test_refund_nets_against_expense_and_empty_period(accounts: dict[str, Any]) -> None:
    assert port.period_totals(D(2026, 11, 1), D(2026, 11, 30)) == []
    post_entry(D(2026, 11, 2), [(accounts["expenses"], "D", "100"), (accounts["hdfc"], "C", "100")])
    post_entry(D(2026, 11, 4), [(accounts["expenses"], "C", "40"), (accounts["hdfc"], "D", "40")])
    (row,) = port.period_totals(D(2026, 11, 1), D(2026, 11, 30))
    assert row.amount == Decimal("60")


def test_balances_as_of_many_one_pass(accounts: dict[str, Any]) -> None:
    post_entry(
        D(2026, 10, 1),
        [(accounts["hdfc"], "D", "1000"), (accounts["equity"], "C", "1000")],
        kind="opening",
    )
    post_entry(D(2026, 11, 1), [(accounts["expenses"], "D", "300"), (accounts["hdfc"], "C", "300")])
    post_entry(D(2026, 11, 1), [(accounts["expenses"], "D", "50"), (accounts["icici"], "C", "50")])
    ids = [accounts["hdfc"].id, accounts["icici"].id]
    got = port.balances_as_of_many(ids, [D(2026, 9, 30), D(2026, 10, 31), D(2026, 11, 30)])
    assert got[(ids[0], D(2026, 9, 30))] == 0
    assert got[(ids[0], D(2026, 10, 31))] == 1000
    assert got[(ids[0], D(2026, 11, 30))] == 700
    assert got[(ids[1], D(2026, 11, 30))] == 50  # a liability grows on credit
    assert port.balances_as_of_many([], [D(2026, 1, 1)]) == {}
    assert port.balances_as_of_many(ids, []) == {}


def test_entries_changed_since_finds_back_dated_posting(accounts: dict[str, Any]) -> None:
    t0 = dt.datetime(2026, 11, 1, tzinfo=dt.UTC)
    post_entry(
        D(2026, 10, 5),
        [(accounts["expenses"], "D", "1"), (accounts["hdfc"], "C", "1")],
        posted_at=t0,
    )
    late = post_entry(
        D(2026, 10, 6),
        [(accounts["expenses"], "D", "2"), (accounts["hdfc"], "C", "2")],
        posted_at=t0 + dt.timedelta(days=5),
    )
    post_entry(
        D(2026, 12, 6),
        [(accounts["expenses"], "D", "2"), (accounts["hdfc"], "C", "2")],
        posted_at=t0 + dt.timedelta(days=6),
    )
    found = port.entries_changed_since(D(2026, 10, 31), t0 + dt.timedelta(days=1))
    assert [c.entry_id for c in found] == [late.id]


def test_locked_through(accounts: dict[str, Any]) -> None:
    assert port.locked_through(D(2026, 11, 30)) is None
    Period.objects.create(month="2026-09", state="locked")
    Period.objects.create(month="2026-12", state="locked")
    Period.objects.create(month="2026-10", state="open")
    assert port.locked_through(D(2026, 11, 30)) == D(2026, 9, 30)
    assert port.locked_through(D(2026, 12, 10)) == D(2026, 12, 10)
    Period.objects.create(month="2025-12", state="locked")
    assert port.locked_through(D(2025, 12, 31)) == D(2025, 12, 31)

"""T035: 35-day rule, missing month, complete-to, accounts without statements are not stale."""

from __future__ import annotations

import datetime as dt

from pfm.common.networth_contract import Kind
from pfm.networth.domain.freshness import freshness
from tests.fakes.networth import item

D = dt.date
TODAY = D(2026, 11, 30)


def test_no_statement_accounts_are_never_stale() -> None:
    got = freshness([item(Kind.CASH, "5", label="Wallet")], TODAY)
    assert got.stale_accounts == [] and got.complete_to is None


def test_recent_statement_is_fresh_and_complete_to_last_full_month() -> None:
    got = freshness([item(Kind.BANK_ACCOUNT, last_reconciled_through=D(2026, 10, 31))], TODAY)
    assert got.stale_accounts == [] and got.complete_to == D(2026, 10, 31)
    assert got.stale_after_days == 35


def test_old_statement_is_stale_after_threshold_only() -> None:
    edge = item(Kind.BANK_ACCOUNT, last_reconciled_through=TODAY - dt.timedelta(days=35))
    old = item(
        Kind.BANK_ACCOUNT, label="Old", last_reconciled_through=TODAY - dt.timedelta(days=36)
    )
    got = freshness([edge, old], TODAY)
    assert [(s.label, s.reason) for s in got.stale_accounts] == [("Old", "no_recent_statement")]
    assert freshness([edge, old], TODAY, 40).stale_accounts == []


def test_missing_month_makes_it_stale_and_sets_complete_to() -> None:
    a = item(
        Kind.BANK_ACCOUNT,
        label="B",
        last_reconciled_through=D(2026, 10, 31),
        missing_months=("2026-08",),
    )
    b = item(Kind.BANK_ACCOUNT, label="A", missing_months=("2026-09", "2026-10"))
    got = freshness([a, b], TODAY)
    assert [(s.label, s.reason) for s in got.stale_accounts] == [
        ("A", "missing_month"),
        ("B", "missing_month"),
    ]
    assert got.complete_to == D(2026, 7, 31)

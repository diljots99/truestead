from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pfm.ingestion.domain import gate

D = Decimal
d = dt.date


def ln(n: int, amount: str, direction: str, bal: str | None, day: int = 1) -> gate.GateLine:
    return gate.GateLine(n, d(2026, 10, day), D(amount), direction, D(bal) if bal else None)


def run(lines, opening="100.00", closing="150.00", **kw):  # type: ignore[no-untyped-def]
    return gate.run(
        statement_type=kw.get("t", "bank_account"),
        opening=D(opening) if opening else None,
        closing=D(closing) if closing else None,
        previous=kw.get("previous"),
        total_due=kw.get("due"),
        lines=lines,
    )


def test_chain_passes_and_reports_first_break() -> None:
    ok = [ln(1, "100", "credit", "200.00"), ln(2, "50", "debit", "150.00")]
    assert run(ok).passed and run(ok).check == "chain"
    bad = [ln(1, "100", "credit", "200.00"), ln(2, "51", "debit", "150.00", day=20)]
    r = run(bad)
    assert (
        not r.passed
        and r.break_ordinal == 2
        and r.expected == D("149.00")
        and r.found == D("150.00")
    )
    assert "possible missing page" in (r.note or "")


def test_chain_closing_mismatch_and_totals() -> None:
    lines = [ln(1, "10", "credit", "110.00")]
    r = run(lines, closing="999.00")
    assert not r.passed and r.break_ordinal == 1
    r = run([], closing="1.00")
    assert not r.passed and r.break_ordinal is None
    nobal = [ln(1, "10", "credit", None)]
    assert run(nobal, closing="110.00").check == "totals"
    assert not run(nobal, closing="111.00").passed


def test_unknown_balances_fail() -> None:
    assert not run([], opening=None).passed
    assert not run([], closing=None).passed
    assert not gate.run(
        statement_type="credit_card",
        opening=None,
        closing=None,
        previous=None,
        total_due=None,
        lines=[],
    ).passed


def test_card_totals() -> None:
    lines = [ln(1, "40", "debit", None), ln(2, "10", "credit", None)]
    ok = gate.run(
        statement_type="credit_card",
        opening=None,
        closing=None,
        previous=D("100"),
        total_due=D("130"),
        lines=lines,
    )
    assert ok.passed and ok.check == "card_totals"
    bad = gate.run(
        statement_type="credit_card",
        opening=None,
        closing=None,
        previous=D("100"),
        total_due=D("131"),
        lines=lines,
    )
    assert not bad.passed


def test_balance_after() -> None:
    lines = [
        ln(1, "10", "credit", None, 1),
        ln(2, "3", "debit", None, 9),
        gate.GateLine(3, None, D(5), "debit"),
    ]
    assert gate.balance_after(D(100), lines, d(2026, 10, 5)) == D(110)
    assert gate.balance_after(D(100), lines, d(2026, 10, 30)) == D(107)
    assert gate.balance_after(D(100), lines, d(2026, 10, 30), owed_positive=True) == D(93)

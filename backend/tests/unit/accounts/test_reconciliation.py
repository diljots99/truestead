"""T043: the reconciliation rules."""

from __future__ import annotations

import datetime as dt
import uuid

import pytest

from pfm.accounts.domain import reconciliation as r
from pfm.common.money import Money

D = dt.date
START, END = D(2026, 10, 1), D(2026, 10, 31)


def line(day: dt.date, amount: str, desc: str = "x") -> r.LineFacts:
    return r.LineFacts(uuid.uuid4(), uuid.uuid4(), day, Money(amount), desc)


def summary(
    closing: str,
    ledger: str,
    inside: list[r.LineFacts],
    marked: set[uuid.UUID],
    outside: list[r.LineFacts] | None = None,
) -> r.Summary:
    return r.summarise(
        closing=Money(closing),
        ledger_balance=Money(ledger),
        lines_in_period=inside,
        nearby_outside=outside or [],
        marked=marked,
        start=START,
        end=END,
    )


def test_reconcile_needs_equal_balances_and_every_line_marked() -> None:
    a, b = line(D(2026, 10, 5), "100.00"), line(D(2026, 10, 20), "40.00")
    ok = summary("18240.00", "18240.00", [a, b], {a.line_id, b.line_id})
    assert ok.can_reconcile and ok.difference.as_string() == "0.00" and ok.likely_causes == ()
    assert (ok.marked_count, ok.unmarked_count) == (2, 0)
    unmarked = summary("18240.00", "18240.00", [a, b], {a.line_id})
    assert not unmarked.can_reconcile and unmarked.unmarked_count == 1
    off = summary("18000.00", "18240.00", [a, b], {a.line_id, b.line_id})
    assert not off.can_reconcile and off.difference.as_string() == "240.00"  # ledger minus closing


def test_likely_causes_name_unmarked_boundary_and_difference_sized_lines() -> None:
    early, middle, late = (
        line(D(2026, 10, 2), "10.00"),
        line(D(2026, 10, 15), "240.00"),
        line(D(2026, 10, 30), "5.00"),
    )
    before, after = line(D(2026, 9, 29), "7.00"), line(D(2026, 11, 2), "8.00")
    result = summary("18000.00", "18240.00", [early, middle, late], set(), [before, after])
    reasons = {(c.line_id, c.reason) for c in result.likely_causes}
    assert (early.line_id, "unmarked_in_period") in reasons and (
        early.line_id,
        "near_start_boundary",
    ) in reasons
    assert (late.line_id, "near_end_boundary") in reasons and (
        middle.line_id,
        "amount_equals_difference",
    ) in reasons
    assert (before.line_id, "near_start_boundary") in reasons and (
        after.line_id,
        "near_end_boundary",
    ) in reasons
    assert (middle.line_id, "near_start_boundary") not in reasons and (
        middle.line_id,
        "near_end_boundary",
    ) not in reasons
    marked = summary("18000.00", "18240.00", [middle], {middle.line_id})
    assert [c.reason for c in marked.likely_causes] == ["amount_equals_difference"]


def test_chain_and_date_gaps() -> None:
    assert r.chain_gap(Money("100.00"), Money("100.00")) is None
    assert r.chain_gap(Money("100.00"), Money("90.00")).as_string() == "-10.00"  # type: ignore[union-attr]
    assert r.chain_gap(None, Money("90.00")) is None
    assert (
        r.chain_gap(Money("100.00", "USD"), Money("100.00")) is None
    )  # different currency: no comparison
    assert r.date_gap_days(D(2026, 9, 30), D(2026, 10, 1)) is None  # back to back
    assert r.date_gap_days(D(2026, 9, 30), D(2026, 10, 15)) == 14
    assert r.date_gap_days(None, D(2026, 10, 1)) is None
    assert r.date_gap_days(D(2026, 10, 10), D(2026, 10, 5)) is None  # overlap is handled elsewhere


def test_a_period_must_be_in_order_and_not_in_the_future() -> None:
    r.validate_period(START, END, D(2026, 11, 30))
    with pytest.raises(r.StatementRuleError, match="before it starts"):
        r.validate_period(END, START, D(2026, 11, 30))
    with pytest.raises(r.StatementRuleError, match="future"):
        r.validate_period(START, D(2026, 12, 31), D(2026, 11, 30))
    assert (
        r.in_period(START, START, END)
        and r.in_period(END, START, END)
        and not r.in_period(D(2026, 11, 1), START, END)
    )


def test_the_state_machine() -> None:
    assert r.next_state("reconcile", "received") == "reconciled"
    assert r.next_state("reconcile", "broken") == "reconciled"
    assert r.next_state("unreconcile", "reconciled") == "received"
    assert r.next_state("break", "reconciled") == "broken"
    for state in ("received", "reconciled", "broken"):
        assert r.next_state("supersede", state) == "superseded"
    for action, state in (
        ("reconcile", "reconciled"),
        ("reconcile", "superseded"),
        ("unreconcile", "received"),
        ("break", "received"),
    ):
        with pytest.raises(r.StatementRuleError, match=state):
            r.next_state(action, state)


def test_balance_sign_follows_the_account_nature() -> None:
    """A card's closing balance is the amount owed (positive); a savings balance is money held.
    The difference is always the ledger's natural-sign balance minus the statement's closing."""
    assert summary(
        "-500.00", "-500.00", [], set()
    ).can_reconcile  # overdrawn savings or overpaid card
    assert summary("8000.00", "7000.00", [], set()).difference.as_string() == "-1000.00"

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pfm.ingestion.domain import duplicates, gate, matching, upi

pytestmark = pytest.mark.property
amounts = st.decimals(min_value=Decimal("0.01"), max_value=Decimal("99999.99"), places=2)
txns = st.lists(st.tuples(amounts, st.sampled_from(["debit", "credit"])), min_size=1, max_size=25)


def build(
    opening: Decimal, items: list[tuple[Decimal, str]]
) -> tuple[list[gate.GateLine], Decimal]:
    lines, running = [], opening
    for i, (amt, direction) in enumerate(items, 1):
        line = gate.GateLine(i, dt.date(2026, 10, 1), amt, direction)
        running += gate.effect(line, False)
        lines.append(gate.GateLine(i, line.date, amt, direction, running))
    return lines, running


@given(txns, st.integers(min_value=0, max_value=24), amounts)
def test_gate_rejects_any_single_altered_amount(items, index, delta) -> None:  # type: ignore[no-untyped-def]
    opening = Decimal("1000000.00")
    lines, closing = build(opening, items)
    assert gate.run(
        statement_type="bank_account",
        opening=opening,
        closing=closing,
        previous=None,
        total_due=None,
        lines=lines,
    ).passed
    i = index % len(lines)
    broken = list(lines)
    broken[i] = gate.GateLine(
        lines[i].ordinal,
        lines[i].date,
        lines[i].amount + delta,
        lines[i].direction,
        lines[i].balance,
    )
    result = gate.run(
        statement_type="bank_account",
        opening=opening,
        closing=closing,
        previous=None,
        total_due=None,
        lines=broken,
    )
    assert not result.passed and result.break_ordinal == lines[i].ordinal
    no_balances = [gate.GateLine(b.ordinal, b.date, b.amount, b.direction) for b in broken]
    assert not gate.run(
        statement_type="bank_account",
        opening=opening,
        closing=closing,
        previous=None,
        total_due=None,
        lines=no_balances,
    ).passed


@given(st.lists(st.tuples(st.integers(1, 5), amounts), min_size=1, max_size=20))
def test_identical_lines_never_merge(items) -> None:  # type: ignore[no-untyped-def]
    lines = [duplicates.SigLine(dt.date(2026, 10, d), a, "debit", "same") for d, a in items]
    sigs = duplicates.line_signatures(lines)
    assert len(set(sigs)) == len(sigs)
    assert sigs == duplicates.line_signatures(lines)


@given(st.lists(amounts, min_size=1, max_size=8), st.lists(amounts, min_size=1, max_size=8))
def test_no_entry_assigned_twice(line_amounts, cand_amounts) -> None:  # type: ignore[no-untyped-def]
    day = dt.date(2026, 10, 5)
    lines = [matching.MatchLine(i, day, a, "debit") for i, a in enumerate(line_amounts)]
    cands = [
        matching.Candidate(f"e{i}", day, a, "debit", "manual") for i, a in enumerate(cand_amounts)
    ]
    got, _ = matching.assign(lines, cands)
    assert len({a.entry_id for a in got}) == len(got)
    assert len({a.key for a in got}) == len(got)


@given(
    st.lists(st.integers(1, 28), min_size=1, max_size=15), st.integers(1, 28), st.integers(1, 28)
)
def test_overlap_union_posted_once(days, a, b) -> None:  # type: ignore[no-untyped-def]
    """Two statements overlapping: lines of the second already seen are never new."""
    lines = [
        duplicates.SigLine(dt.date(2026, 10, d), Decimal("5.00"), "debit", "x")
        for d in sorted(days)
    ]
    sigs = duplicates.line_signatures(lines)
    known = set(sigs[: len(sigs) // 2])
    status = duplicates.classify(
        sigs, [ln.date for ln in lines], known, duplicates.Trim(None, None)
    )
    assert [s for s in status if s == "new"] == ["new"] * (len(sigs) - len(known))


@given(st.text(max_size=80))
def test_upi_never_invents_keys_and_never_raises(text: str) -> None:
    status, parts = upi.parse(text)
    assert status in {"not_upi", "parsed", "unparsed"}
    if parts:
        assert set(parts) <= set(upi.KEYS)
        assert all(v and v in text for v in parts.values() if v not in ("debit", "credit"))

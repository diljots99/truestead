"""T076: statement coverage classification (research R7)."""

from __future__ import annotations

import datetime as dt

from pfm.accounts.domain import coverage as c

D = dt.date
TODAY = D(2026, 11, 20)
OPENED = D(2026, 4, 1)


def span(start: dt.date, end: dt.date, state: str = "reconciled", sid: str = "s") -> c.Span:
    return c.Span(start, end, state, sid)


def run(
    spans: list[c.Span], expected: bool = True, closed: dt.date | None = None
) -> dict[str, c.MonthCoverage]:
    rows = c.classify(
        "2026-03",
        "2026-11",
        opened=OPENED,
        closed=closed,
        spans=spans,
        today=TODAY,
        expected=expected,
    )
    return {r.month: r for r in rows}


def states(rows: dict[str, c.MonthCoverage]) -> dict[str, str]:
    return {k: v.state for k, v in rows.items()}


def test_scenario_1_missing_months_between_reconciled_ones_and_not_yet_due_for_now() -> None:
    spans = [
        span(D(2026, 4, 1), D(2026, 4, 30), sid="apr"),
        span(D(2026, 5, 1), D(2026, 5, 31), sid="may"),
        span(D(2026, 6, 1), D(2026, 6, 30), sid="jun"),
        span(D(2026, 8, 1), D(2026, 8, 31), sid="aug"),
    ]
    assert states(run(spans)) == {
        "2026-03": "not_applicable",
        "2026-04": "reconciled",
        "2026-05": "reconciled",
        "2026-06": "reconciled",
        "2026-07": "missing",
        "2026-08": "reconciled",
        "2026-09": "missing",
        "2026-10": "missing",
        "2026-11": "not_yet_due",
    }


def test_a_cycle_that_straddles_two_months_leaves_both_partial_with_the_uncovered_days() -> None:
    rows = run([span(D(2026, 10, 15), D(2026, 11, 14), sid="cycle")])
    assert rows["2026-10"].state == "partial"
    assert rows["2026-10"].uncovered_ranges == ((D(2026, 10, 1), D(2026, 10, 14)),)
    assert rows["2026-10"].statement_ids == ("cycle",)
    assert rows["2026-11"].state == "not_yet_due"
    both = run([span(D(2026, 9, 15), D(2026, 10, 14)), span(D(2026, 10, 15), D(2026, 11, 14))])
    assert both["2026-10"].state == "reconciled"
    assert both["2026-09"].uncovered_ranges == ((D(2026, 9, 1), D(2026, 9, 14)),)


def test_received_only_broken_and_mixed_statements_are_named() -> None:
    received = run(
        [span(D(2026, 9, 1), D(2026, 9, 30), "received"), span(D(2026, 10, 1), D(2026, 10, 31))]
    )
    assert received["2026-09"].state == "received_not_reconciled"
    assert received["2026-10"].state == "reconciled"
    mixed = run(
        [span(D(2026, 9, 1), D(2026, 9, 15), "received"), span(D(2026, 9, 16), D(2026, 9, 30))]
    )
    assert mixed["2026-09"].state == "received_not_reconciled"
    broken = run(
        [span(D(2026, 9, 1), D(2026, 9, 10), "broken"), span(D(2026, 9, 11), D(2026, 9, 30))]
    )
    assert broken["2026-09"].state == "broken"
    partly = run([span(D(2026, 9, 1), D(2026, 9, 10), "broken")])
    assert partly["2026-09"].uncovered_ranges == ((D(2026, 9, 11), D(2026, 9, 30)),)


def test_months_before_opening_and_after_closing_are_not_applicable() -> None:
    rows = run([], closed=D(2026, 8, 15))
    assert rows["2026-03"].state == "not_applicable"
    assert rows["2026-08"].state == "missing" and rows["2026-08"].uncovered_ranges == (
        (D(2026, 8, 1), D(2026, 8, 15)),
    )
    assert rows["2026-09"].state == "not_applicable" and rows["2026-11"].state == "not_applicable"
    half = run([span(D(2026, 8, 1), D(2026, 8, 15))], closed=D(2026, 8, 15))
    assert half["2026-08"].state == "reconciled"  # only the days the account existed count
    opened_mid = c.classify(
        "2026-04",
        "2026-04",
        opened=D(2026, 4, 20),
        closed=None,
        spans=[span(D(2026, 4, 20), D(2026, 4, 30))],
        today=TODAY,
        expected=True,
    )
    assert opened_mid[0].state == "reconciled"


def test_the_current_month_and_later_are_not_yet_due() -> None:
    rows = c.classify(
        "2026-10", "2026-12", opened=OPENED, closed=None, spans=[], today=TODAY, expected=True
    )
    assert [r.state for r in rows] == ["missing", "not_yet_due", "not_yet_due"]
    assert (
        c.classify(
            "2026-11",
            "2026-11",
            opened=OPENED,
            closed=None,
            spans=[],
            today=D(2026, 11, 1),
            expected=True,
        )[0].state
        == "not_yet_due"
    )


def test_an_account_whose_statements_are_not_expected_shows_no_gaps() -> None:
    rows = run([span(D(2026, 6, 1), D(2026, 6, 30))], expected=False)
    assert rows["2026-06"].state == "reconciled"  # a statement it has is still shown
    assert rows["2026-07"].state == "not_applicable"  # nothing is missing
    assert rows["2026-10"].state == "not_applicable"
    partly = run([span(D(2026, 6, 1), D(2026, 6, 10))], expected=False)
    assert partly["2026-06"].state == "not_applicable"
    assert not {m.state for m in rows.values()} & {"missing", "partial"}


def test_helpers_move_between_months() -> None:
    assert c.add_months("2026-11", 1) == "2026-12" and c.add_months("2026-12", 1) == "2027-01"
    assert c.add_months("2026-01", -1) == "2025-12" and c.add_months("2026-03", -11) == "2025-04"
    assert c.months_between("2026-11", "2027-01") == ["2026-11", "2026-12", "2027-01"]
    assert c.months_between("2026-11", "2026-10") == []
    assert c.month_bounds("2028-02") == (D(2028, 2, 1), D(2028, 2, 29))
    assert c.month_key(D(2026, 3, 9)) == "2026-03"
    assert {"missing", "partial", "received_not_reconciled", "broken"} == c.GAP_STATES

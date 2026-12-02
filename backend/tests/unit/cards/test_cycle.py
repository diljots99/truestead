import datetime as dt

from pfm.cards.domain import cycle


def test_next_dates_clamp_to_month_end():
    assert cycle.next_statement_date(31, dt.date(2026, 2, 10)) == dt.date(2026, 2, 28)
    assert cycle.next_statement_date(18, dt.date(2026, 11, 18)) == dt.date(2026, 12, 18)
    assert cycle.next_statement_date(18, dt.date(2026, 12, 20)) == dt.date(2027, 1, 18)
    assert cycle.expected_dates(18, 20, dt.date(2026, 11, 18)) == (
        dt.date(2026, 12, 18),
        dt.date(2027, 1, 7),
    )


def test_proposal_needs_two_consistent_statements():
    s = [
        (dt.date(2026, 10, 18), dt.date(2026, 11, 7)),
        (dt.date(2026, 11, 18), dt.date(2026, 12, 8)),
    ]
    assert cycle.propose(s[:1]) is None
    assert cycle.propose(s) == cycle.CycleProposal(18, 20)


def test_proposal_accepts_month_end_clamping_and_rejects_scatter():
    clamped = [
        (dt.date(2026, 1, 31), dt.date(2026, 2, 20)),
        (dt.date(2026, 2, 28), dt.date(2026, 3, 20)),
    ]
    assert cycle.propose(clamped) is not None
    scattered = [
        (dt.date(2026, 1, 5), dt.date(2026, 1, 25)),
        (dt.date(2026, 2, 19), dt.date(2026, 3, 11)),
    ]
    assert cycle.propose(scattered) is None
    wide = [
        (dt.date(2026, 1, 18), dt.date(2026, 2, 7)),
        (dt.date(2026, 2, 18), dt.date(2026, 3, 30)),
    ]
    assert cycle.propose(wide) is None
    zero = [
        (dt.date(2026, 1, 18), dt.date(2026, 1, 18)),
        (dt.date(2026, 2, 18), dt.date(2026, 2, 18)),
    ]
    assert cycle.propose(zero) is None

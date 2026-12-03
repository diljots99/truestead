"""T080: reminder rule resolution and moments."""

from __future__ import annotations

import datetime as dt

from pfm.obligations.domain.reminder_rules import Rule, local_nine, reminder_moments, resolve


def test_resolution_order() -> None:
    household, kind, ob = Rule((5,)), Rule((4,)), Rule((3,))
    assert resolve(None, None, None, None) == Rule()
    assert resolve(None, ob, kind, household) == ob
    assert resolve(None, None, kind, household) == kind
    assert resolve(None, None, None, household) == household


def test_per_obligation_offsets_override_only_the_before_offsets() -> None:
    base = Rule((7,), (2, 5), 30, 3)
    got = resolve([1, 10, 10], None, base, None)
    assert got == Rule((10, 1), (2, 5), 30, 3)


def test_moments_are_nine_local_and_sorted() -> None:
    moments = reminder_moments(dt.date(2026, 12, 10), Rule((7, 0), (1,)))
    assert [(t, o) for t, o, _ in moments] == [
        ("bill_reminder", 7),
        ("bill_reminder", 0),
        ("overdue", -1),
    ]
    assert [m[2].date().day for m in moments] == [3, 10, 11]
    assert all(
        m[2].hour == 9 and m[2].utcoffset() == dt.timedelta(hours=5, minutes=30) for m in moments
    )
    assert local_nine(dt.date(2026, 1, 1), "UTC").utcoffset() == dt.timedelta(0)

"""T081: quiet-hours shift and combining."""

from __future__ import annotations

import datetime as dt
import uuid

from pfm.notifications.domain.combine import Due, combine
from pfm.notifications.domain.quiet_hours import in_quiet_hours, shift_out_of_quiet

T = dt.time
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def test_window_crossing_midnight() -> None:
    start, end = T(22), T(7)
    assert in_quiet_hours(T(23), start, end) and in_quiet_hours(T(3), start, end)
    assert not in_quiet_hours(T(12), start, end) and not in_quiet_hours(T(7), start, end)


def test_same_day_window_and_empty_window() -> None:
    assert in_quiet_hours(T(13), T(12), T(14)) and not in_quiet_hours(T(14), T(12), T(14))
    assert not in_quiet_hours(T(3), T(0), T(0))


def test_shift_evening_goes_to_next_morning_and_early_morning_to_same_day() -> None:
    evening = dt.datetime(2026, 12, 1, 23, 0, tzinfo=IST)
    assert shift_out_of_quiet(evening, T(22), T(7)) == dt.datetime(2026, 12, 2, 7, 0, tzinfo=IST)
    early = dt.datetime(2026, 12, 1, 3, 0, tzinfo=IST)
    assert shift_out_of_quiet(early, T(22), T(7)) == dt.datetime(2026, 12, 1, 7, 0, tzinfo=IST)
    noon = dt.datetime(2026, 12, 1, 12, 0, tzinfo=IST)
    assert shift_out_of_quiet(noon, T(22), T(7)) == noon


def test_shift_same_day_window() -> None:
    at = dt.datetime(2026, 12, 1, 12, 30, tzinfo=IST)
    assert shift_out_of_quiet(at, T(12), T(14)) == dt.datetime(2026, 12, 1, 14, 0, tzinfo=IST)


def test_combine_groups_by_member_and_time() -> None:
    m1, m2 = uuid.uuid4(), uuid.uuid4()
    t1, t2 = dt.datetime(2026, 12, 1, 9, tzinfo=IST), dt.datetime(2026, 12, 2, 9, tzinfo=IST)
    due = [
        Due(uuid.uuid4(), m1, "bill_reminder", t1),
        Due(uuid.uuid4(), m1, "overdue", t1),
        Due(uuid.uuid4(), m1, "overdue", t2),
        Due(uuid.uuid4(), m2, "overdue", t1),
    ]
    groups = combine(due)
    assert len(groups) == 3 and len(groups[(m1, t1)]) == 2

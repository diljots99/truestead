"""T122: backup retention selection."""

from __future__ import annotations

import datetime as dt

from pfm.documents.domain import retention
from pfm.documents.infrastructure import backup


def test_dumps_older_than_90_days_are_selected_and_the_name_format_is_fixed() -> None:
    assert backup.dump_name(dt.date(2026, 3, 4)) == "db-2026-03-04.dump.age"
    assert backup.DUMP_PATTERN.match("db-2026-03-04.dump.age")
    assert not backup.DUMP_PATTERN.match("db-2026-03-04.dump")
    today = dt.date(2026, 12, 1)
    assert retention.dump_expired(dt.date(2026, 8, 31), today, 90)
    assert not retention.dump_expired(dt.date(2026, 9, 2), today, 90)


def test_an_object_copy_is_selected_only_when_its_tombstone_is_older_than_90_days() -> None:
    now = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)
    assert retention.backup_copy_due(now - dt.timedelta(days=91), now, 90)
    assert not retention.backup_copy_due(now - dt.timedelta(days=90), now, 90)
    assert not retention.backup_copy_due(now - dt.timedelta(days=10), now, 90)

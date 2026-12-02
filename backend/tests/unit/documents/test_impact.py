"""T109: impact and retention rules."""

from __future__ import annotations

import datetime as dt

from pfm.documents.domain import impact, retention


def test_person_only_or_unlinked_is_light_anything_else_is_heavy() -> None:
    assert not impact.is_heavy([])
    assert not impact.is_heavy(["person", "person"])
    assert impact.is_heavy(["person", "journal_entry"])
    assert impact.is_heavy(["statement"])


def test_the_token_changes_when_links_change_and_ignores_order() -> None:
    assert impact.impact_token(["a", "b"]) == impact.impact_token(["b", "a"])
    assert impact.impact_token(["a"]) != impact.impact_token(["a", "b"])
    assert impact.impact_token([]) == impact.impact_token([])


def test_purge_and_backup_dates() -> None:
    binned = dt.datetime(2026, 11, 1, tzinfo=dt.UTC)
    assert retention.purge_at(binned, 30) == dt.datetime(2026, 12, 1, tzinfo=dt.UTC)
    assert not retention.is_purge_due(binned, dt.datetime(2026, 11, 30, 23, tzinfo=dt.UTC), 30)
    assert retention.is_purge_due(binned, dt.datetime(2026, 12, 1, tzinfo=dt.UTC), 30)
    purged = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
    assert not retention.backup_copy_due(purged, purged + dt.timedelta(days=90), 90)
    assert retention.backup_copy_due(purged, purged + dt.timedelta(days=91), 90)
    assert retention.dump_expired(dt.date(2026, 1, 1), dt.date(2026, 4, 2), 90)
    assert not retention.dump_expired(dt.date(2026, 1, 1), dt.date(2026, 4, 1), 90)

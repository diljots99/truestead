"""When a user last viewed a date, and what changed since (R4, FR-021)."""

from __future__ import annotations

import datetime as dt
from dataclasses import asdict
from typing import Any

from pfm.common import registry
from pfm.common.clock import get_clock
from pfm.common.networth_contract import ChangeRef
from pfm.ledger.application import reporting_port
from pfm.networth.infrastructure.models import DashboardViewMark

RETENTION_DAYS = 730


def last_viewed(user_id: int, key: str) -> dt.datetime | None:
    row = DashboardViewMark.objects.filter(user_id=user_id, view_key=key).first()
    return row.viewed_at if row else None


def mark_viewed(user_id: int, key: str) -> None:
    now = get_clock().now()
    DashboardViewMark.objects.update_or_create(
        user_id=user_id, view_key=key, defaults={"viewed_at": now}
    )


def changes_since(as_of: dt.date, since: dt.datetime | None) -> list[ChangeRef]:
    """Records dated on or before `as_of` but created after `since`; nothing when never viewed."""
    if since is None:
        return []
    found = [
        ChangeRef("entry", str(e.entry_id), e.entry_date, e.posted_at, str(e.entry_id))
        for e in reporting_port.entries_changed_since(as_of, since)
    ]
    for contributor in registry.contributors():
        found.extend(contributor.changed_since(as_of, since))
    return sorted(found, key=lambda c: (c.created_at, c.id))


def change_json(c: ChangeRef) -> dict[str, Any]:
    body = asdict(c)
    body["dated"] = c.dated.isoformat()
    body["created_at"] = c.created_at.isoformat()
    return body


def purge_old_marks() -> int:
    """Delete marks older than 24 months (nightly job, T090)."""
    cutoff = get_clock().now() - dt.timedelta(days=RETENTION_DAYS)
    deleted, _ = DashboardViewMark.objects.filter(viewed_at__lt=cutoff).delete()
    return int(deleted)

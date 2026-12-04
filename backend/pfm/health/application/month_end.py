"""Persist the last month-end for the household and each member (T058, Q8)."""

from __future__ import annotations

import datetime as dt

from pfm.health.application import compute as comp
from pfm.health.application import ports as p
from pfm.health.application import settings as settings_app
from pfm.health.application import snapshots
from pfm.identity.application import membership, people


def snapshot_last_month_end(today: dt.date) -> int:
    """Returns how many scopes were stored. Idempotent: an existing snapshot is left alone."""
    day = today if comp.is_month_end(today) else today.replace(day=1) - dt.timedelta(days=1)
    owner = membership.owner_actor()
    if owner is None:
        return 0
    scopes = [None, *(x.id for x in people.list_people(include_inactive=False) if x.in_household)]
    version = settings_app.in_force_at(snapshots._end_of_day(day))
    for person in scopes:
        q = p.Query(person, "responsibility", day, today, True, owner.person_id, owner.user_id)
        snapshots.ensure(q, version)
    return len(scopes)

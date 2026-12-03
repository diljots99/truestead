"""T090: the nightly job removes marks older than 24 months, per household."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from pfm.networth.infrastructure import tasks
from pfm.networth.infrastructure.models import DashboardViewMark

pytestmark = pytest.mark.django_db


def test_old_marks_are_deleted_and_recent_ones_kept(household: Any, fixed_clock: Any) -> None:
    now = fixed_clock.now()
    for i, age in enumerate((10, 729, 731, 2000)):
        DashboardViewMark.objects.create(
            user_id=1, view_key=f"asof:{i}", viewed_at=now - dt.timedelta(days=age)
        )
    assert tasks.purge_view_marks_for(str(household["tenant"].id)) == 2
    assert sorted(DashboardViewMark.objects.values_list("view_key", flat=True)) == [
        "asof:0",
        "asof:1",
    ]
    assert tasks.purge_view_marks() >= 0

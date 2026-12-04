"""T082 (SC-004): no alert is scheduled for a paid, waived, cancelled, skipped or covered occurrence."""

from __future__ import annotations

import datetime as dt
from types import SimpleNamespace
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pfm.obligations.application import reminders

pytestmark = pytest.mark.property
CLOSED = ["paid", "waived", "cancelled", "skipped", "covered"]


@given(status=st.sampled_from(CLOSED), due=st.dates(dt.date(2026, 1, 1), dt.date(2030, 12, 31)))
def test_closed_occurrences_get_no_alerts(status: str, due: dt.date) -> None:
    occ: Any = SimpleNamespace(
        due_date=due, obligation=SimpleNamespace(state="active"), terms=SimpleNamespace()
    )
    original = reminders.read_model.summaries
    reminders.read_model.summaries = lambda occs, today: [{"status": status}]  # type: ignore[assignment]
    try:
        assert reminders.schedule_occurrence(occ, dt.date(2026, 6, 1)) == 0
    finally:
        reminders.read_model.summaries = original  # type: ignore[assignment]

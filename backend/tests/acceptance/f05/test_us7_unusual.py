"""T121: each planted case alerts once; normal history raises under 3 a month (SC-007)."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from pfm.audit.application.services import SYSTEM
from pfm.categorisation.application import engine
from pfm.insights.application import spending_alerts
from pfm.ledger.application import categories
from tests.integration.insights.test_insights import history

pytestmark = pytest.mark.django_db


def tag(entry: Any, cat: Any, ref: str) -> None:
    categories.tag_line(
        entry.lines.get(ledger_account__type="expense"), cat(ref), source="owner", actor=SYSTEM
    )


def test_normal_history_raises_fewer_than_three_alerts_a_month(
    household: Any, poster: Any, cat: Any
) -> None:
    history(poster, cat)
    for month_end in (dt.date(2026, 9, 30), dt.date(2026, 10, 31), dt.date(2026, 11, 30)):
        assert len(spending_alerts.evaluate(month_end)) < 3


def test_each_planted_case_alerts_exactly_once(household: Any, poster: Any, cat: Any) -> None:
    history(poster, cat)
    for d in ("2026-06-15", "2026-07-15", "2026-08-15"):
        tag(poster("Bank", amount="100.00", date=d), cat, "exp.fees")
    engine.categorise_entry(poster("Brand New Store", amount="9000.00", date="2026-11-20").id)
    for _ in range(2):
        engine.categorise_entry(poster("Cafe", amount="250.00", date="2026-11-21").id)
    tag(poster("Bank", amount="600.00", date="2026-11-23"), cat, "exp.fees")
    first = spending_alerts.evaluate(dt.date(2026, 11, 30))
    by_type: dict[str, int] = {}
    for alert in first:
        by_type[alert.type] = by_type.get(alert.type, 0) + 1
    assert {"new_payee", "duplicate", "fee_spike"} <= set(by_type)
    assert by_type["duplicate"] == 1 and by_type["fee_spike"] == 1
    assert spending_alerts.evaluate(dt.date(2026, 11, 30)) == []

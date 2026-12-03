"""T130: UPI totals are consistent: every grouping adds up to the summary (US8)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest

from pfm.categorisation.application import engine
from pfm.identity.application.membership import actor_for
from pfm.insights.application import upi

pytestmark = pytest.mark.django_db


def test_every_grouping_adds_up_to_the_summary(
    household: Any, poster: Any, monkeypatch: Any
) -> None:
    actor = actor_for(household["owner"].pk)
    entries = [
        poster("UPI shop", amount="300.00"),
        poster("UPI friend", amount="200.00"),
        poster("UPI back", amount="50.00", kind="income"),
    ]
    for e in entries:
        engine.categorise_entry(e.id)
    table = {
        entries[0].id: SimpleNamespace(upi_status="parsed", vpa="shop@x", payee="Shop"),
        entries[1].id: SimpleNamespace(upi_status="parsed", vpa="f@y", payee="Friend"),
        entries[2].id: SimpleNamespace(upi_status="parsed", vpa="f@y", payee="Friend"),
    }
    monkeypatch.setattr(upi, "line_facts", lambda ids: {i: table[i] for i in ids if i in table})
    start, end = dt.date(2026, 11, 1), dt.date(2026, 11, 30)
    summary = upi.summary(actor, start, end)
    for by in ("payee", "vpa", "category", "account"):
        rows = upi.breakdown(actor, start, end, by)
        assert sum(Decimal(str(r["outflow"])) for r in rows) == Decimal(summary["outflow"])
        assert sum(Decimal(str(r["inflow"])) for r in rows) == Decimal(summary["inflow"])
    assert Decimal(summary["people"]) + Decimal(summary["merchants"]) == Decimal(
        summary["outflow"]
    ) + Decimal(summary["inflow"])

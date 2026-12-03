"""T111: planted recurring series are found (at least 90%) with at most 1 in 10 false (SC-006)."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from pfm.audit.application.services import SYSTEM
from pfm.categorisation.application import engine
from pfm.insights.application import recurring
from pfm.ledger.application import categories

pytestmark = pytest.mark.django_db

L = "ABCDEFGH"
PLANTED = (
    {  # name: (amount, dates)
        f"Monthly {L[i]}": ("199.00", [dt.date(2026, m, 5 + i % 10) for m in (7, 8, 9, 10, 11)])
        for i in range(6)
    }
    | {
        f"Weekly {L[i]}": (
            "80.00",
            [dt.date(2026, 10, 1 + i) + dt.timedelta(weeks=w) for w in range(5)],
        )
        for i in range(2)
    }
    | {
        "Quarterly A": (
            "1500.00",
            [dt.date(2025, 11, 10), dt.date(2026, 2, 10), dt.date(2026, 5, 10)],
        ),
        "Yearly A": ("999.00", [dt.date(2024, 3, 3), dt.date(2025, 3, 3), dt.date(2026, 3, 3)]),
    }
)
NOISE = {  # irregular spending that must not be proposed
    f"Noise {L[i]}": [dt.date(2026, 7, 1 + i), dt.date(2026, 8, 20), dt.date(2026, 11, 2 + i)]
    for i in range(4)
}


def test_recall_and_false_positives(household: Any, poster: Any, cat: Any) -> None:
    for name, (amount, dates) in PLANTED.items():
        for d in dates:
            e = poster(name, amount=amount, date=d.isoformat())
            engine.categorise_entry(e.id)
            categories.tag_line(
                e.lines.get(ledger_account__type="expense"),
                cat("exp.entertainment"),
                source="owner",
                actor=SYSTEM,
            )
    for i, (name, dates) in enumerate(NOISE.items()):
        for j, d in enumerate(dates):
            e = poster(name, amount=str(17 + i * 211 + j * 97) + ".00", date=d.isoformat())
            engine.categorise_entry(e.id)
            categories.tag_line(
                e.lines.get(ledger_account__type="expense"),
                cat("exp.entertainment"),
                source="owner",
                actor=SYSTEM,
            )
    found = {p.name for p in recurring.run_detection()}
    hits = found & set(PLANTED)
    false = found - set(PLANTED)
    assert len(hits) / len(PLANTED) >= 0.9, sorted(set(PLANTED) - found)
    assert len(false) <= max(1, len(found) // 10), sorted(false)

"""T054, T084: triage and budgets views stay fast on the volume ledger.

Run with `pytest -m performance tests/performance/f05`. Size comes from SEED_ENTRIES (50,000).
"""

from __future__ import annotations

import datetime as dt
import os
import time
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.ledger.infrastructure.management.commands.seed_volume import seed

pytestmark = [pytest.mark.django_db, pytest.mark.performance]
ENTRIES = int(os.environ.get("SEED_ENTRIES", "50000"))


def timed(client: APIClient, url: str) -> tuple[float, Any]:
    started = time.perf_counter()
    response = client.get(f"/api/v1{url}")
    return time.perf_counter() - started, response


def test_the_f05_views_meet_their_budgets_on_the_volume_ledger(
    household: Any, owner_client: APIClient
) -> None:
    seed(ENTRIES)
    timed(owner_client, "/triage/items?limit=1")  # warm-up: imports and the first session
    elapsed, response = timed(owner_client, "/triage/items?limit=50")
    assert response.status_code == 200 and elapsed < 0.3, f"triage items {elapsed:.2f}s"  # T054
    elapsed, response = timed(owner_client, "/triage/summary")
    assert response.status_code == 200 and elapsed < 1.0, f"triage summary {elapsed:.2f}s"
    for month in range(1, 13):
        on = dt.date(2026, month, 1).isoformat()
        elapsed, response = timed(owner_client, f"/budgets/overview?on={on}")
        assert response.status_code == 200 and elapsed < 1.0, (
            f"overview {on} {elapsed:.2f}s"
        )  # T084

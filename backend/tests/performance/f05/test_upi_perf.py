"""T130: the UPI month view stays under 500 ms on the volume ledger."""

from __future__ import annotations

import os
import time
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.ledger.infrastructure.management.commands.seed_volume import seed

pytestmark = [pytest.mark.django_db, pytest.mark.performance]
ENTRIES = int(os.environ.get("SEED_ENTRIES", "50000"))


def test_the_month_view_is_fast(household: Any, owner_client: APIClient) -> None:
    seed(ENTRIES)
    owner_client.get("/api/v1/upi/summary?from=2026-11-01&to=2026-11-30")  # warm-up
    started = time.perf_counter()
    response = owner_client.get("/api/v1/upi/summary?from=2026-11-01&to=2026-11-30")
    elapsed = time.perf_counter() - started
    assert response.status_code == 200 and elapsed < 0.5, f"{elapsed:.2f}s"

# ruff: noqa: F811
"""T073: the plan's targets on the representative twelve-month fixture.

Current score under 1 s, 12-month history under 500 ms, settings save and recompute under 1 s.
Run with `pytest -m performance tests/performance/health`.
"""

from __future__ import annotations

import time
import uuid
from typing import Any

import pytest

from tests.support.health import api, facts  # noqa: F401

pytestmark = [pytest.mark.django_db, pytest.mark.performance]


def timed(call: Any) -> tuple[float, Any]:
    started = time.perf_counter()
    response = call()
    return time.perf_counter() - started, response


def test_health_views_meet_their_budgets(owner_client: Any, facts: Any) -> None:
    facts("twelve-months")
    owner_client.get("/api/v1/health-score")  # warm-up
    elapsed, r = timed(lambda: owner_client.get("/api/v1/health-score"))
    assert r.status_code == 200 and elapsed < 1.0, f"current score {elapsed:.2f}s"
    elapsed, r = timed(lambda: owner_client.get("/api/v1/health-score/history"))
    assert r.status_code == 200 and elapsed < 0.5, f"history {elapsed:.2f}s"
    current = owner_client.get("/api/v1/health-score/settings").json()
    elapsed, r = timed(
        lambda: owner_client.put(
            "/api/v1/health-score/settings",
            {"weights": current["weights"], "bands": current["bands"]},
            format="json",
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
            HTTP_IF_MATCH=str(current["version_no"]),
        )
    )
    assert r.status_code in (200, 201) and elapsed < 1.0, f"settings save {elapsed:.2f}s"

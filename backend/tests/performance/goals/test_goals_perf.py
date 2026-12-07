"""T076 and T113: one projection under 200 ms, a 30-goal list and overview under 1 s.

Run with `pytest -m performance tests/performance/goals`.
"""

from __future__ import annotations

import time
from decimal import Decimal
from typing import Any

import pytest

from tests.integration.goals.test_flows import G, make, owner_person

pytestmark = [pytest.mark.django_db, pytest.mark.performance]


def timed(call: Any) -> tuple[float, Any]:
    started = time.perf_counter()
    response = call()
    return time.perf_counter() - started, response


def test_projection_list_and_overview_meet_their_budgets(owner_client: Any, fakes: Any) -> None:
    me = owner_person()
    first = make(owner_client, "p0")
    for i in range(1, 30):
        make(owner_client, f"p{i}")
    acct = fakes.account("50000.00", shares={me: Decimal("50000")})
    owner_client.post(
        f"{G}/{first['id']}/sources", {"source_kind": "account", "source_id": str(acct)},
        format="json", HTTP_IDEMPOTENCY_KEY="perf",
    )  # fmt: skip
    owner_client.get(f"{G}/{first['id']}/projection")  # warm-up
    seconds, r = timed(lambda: owner_client.get(f"{G}/{first['id']}/projection"))
    assert r.status_code == 200 and seconds < 0.2, seconds
    seconds, r = timed(lambda: owner_client.get(G))
    assert r.status_code == 200 and len(r.json()["items"]) == 30 and seconds < 1.0, seconds
    seconds, r = timed(lambda: owner_client.get(f"{G}/overview"))
    assert r.status_code == 200 and seconds < 1.0, seconds

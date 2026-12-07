from __future__ import annotations

from typing import Any

import pytest

pytestmark = pytest.mark.django_db


def test_create_and_read_goal(owner_client: Any, fakes: Any) -> None:
    r = owner_client.post(
        "/api/v1/goals",
        {"name": "Trip", "type": "custom", "scope": "household",
         "target_date": "2028-01-01", "target_amount": {"amount": "100000.00", "currency": "INR"}},
        format="json", HTTP_IDEMPOTENCY_KEY="k1",
    )  # fmt: skip
    assert r.status_code == 201, r.content
    gid = r.json()["id"]
    assert owner_client.get(f"/api/v1/goals/{gid}").status_code == 200
    assert owner_client.get("/api/v1/goals").status_code == 200
    assert owner_client.get("/api/v1/goals/overview").status_code == 200

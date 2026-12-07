"""T026: the policy endpoints and the identifier reveal."""

from __future__ import annotations

from typing import Any

import pytest

from pfm.identity.infrastructure.models import Membership
from tests.support import insurance as ins


@pytest.fixture
def owner_id(household: Any) -> Any:
    return Membership.objects.get(user=household["owner"]).person_id


def test_create_list_detail_masked_number(owner_client: Any, owner_id: Any) -> None:
    created = ins.post(owner_client, "/policies", ins.policy_body(owner_id))
    assert created.status_code == 201, created.data
    pid = created.data["id"]
    assert created.data["number_last4"] == "5678"
    assert "POL-1234-5678" not in str(created.data)
    listing = ins.get(owner_client, "/policies")
    assert listing.status_code == 200
    assert [i["id"] for i in listing.data["items"]] == [pid]
    assert listing.data["totals"]["by_type"] == {"health_floater": "1000000.00"}
    detail = ins.get(owner_client, f"/policies/{pid}")
    assert detail.data["status"] == "active" and "premium" in detail.data
    assert detail.data["nominee_note"] == "No nominee recorded"

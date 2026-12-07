# ruff: noqa: F811
"""SC-007: every goals endpoint refuses unauthenticated, cross-household and cross-member reads."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from rest_framework.test import APIClient

from tests.integration.goals.conftest import fakes  # noqa: F401
from tests.integration.goals.test_flows import G, make

pytestmark = pytest.mark.django_db
BASE_READS = ["", "/overview", "/prompts", "/rate-assumptions"]
GOAL_READS = [
    "", "/progress", "/projection", "/contributions", "/sources", "/earmarks",
    "/emergency-fund", "/emergency-fund/snapshots", "/outcome",
]  # fmt: skip


def test_unauthenticated_requests_are_refused(db: None) -> None:
    client = APIClient()
    for path in BASE_READS:
        assert client.get(G + path).status_code in (401, 403), path
    assert client.get(f"{G}/{uuid.uuid4()}/progress").status_code in (401, 403)
    assert client.post(G, {}, format="json").status_code in (401, 403)


def test_another_household_sees_nothing(
    owner_client: Any, fakes: Any, other_household: Any, household: Any
) -> None:
    goal = make(owner_client, "iso")
    stranger = APIClient()
    stranger.force_authenticate(other_household["owner"])
    from pfm.common import tenancy

    tenancy.activate_tenant(other_household["tenant"].id)
    assert stranger.get(G).json()["items"] == []
    for path in GOAL_READS:
        assert stranger.get(f"{G}/{goal['id']}{path}").status_code == 404, path
    assert stranger.patch(f"{G}/{goal['id']}", {}, format="json").status_code in (404, 428)
    assert (
        stranger.post(
            f"{G}/{goal['id']}/abandon", format="json", HTTP_IDEMPOTENCY_KEY="iso-x"
        ).status_code
        == 404
    )
    assert stranger.get(f"{G}/overview").json() is not None


def test_a_member_cannot_read_an_unshared_household_goal(
    owner_client: Any, member: Any, fakes: Any
) -> None:
    client, _ = member
    goal = make(owner_client, "hid")
    for path in GOAL_READS:
        assert client.get(f"{G}/{goal['id']}{path}").status_code == 404, path
    assert client.get(G).json()["items"] == []

"""T031, T050, T064, T072, T083, T092, T103, T113: another household sees nothing (SC-009).

A forecast, plans, a scenario and a flag exist in one household. Every read endpoint, asked by the
owner of a different household, answers 404 or an empty list and never names the first household's
accounts or figures.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.common import tenancy
from tests.integration.forecast.conftest import MAIN
from tests.integration.forecast.conftest import shortfall as shortfall
from tests.integration.forecast.test_api_flow import BASE, key, refresh

pytestmark = pytest.mark.django_db
READS = [
    "",
    "/runs",
    "/assumptions",
    "/balances",
    "/items",
    "/flags",
    "/disposable-income",
    "/year-end-savings",
    "/six-month-position",
    "/income-status",
    "/income-proposals",
    "/spending-estimates",
    "/account-minimums",
    "/planned-items",
    "/scenarios",
    "/accuracy",
    "/accuracy/records",
]


def seed(client: APIClient) -> dict[str, str]:
    """Plans and a scenario in the first household, after a run that flags a shortfall."""
    run = refresh(client)
    body = {"name": "Course", "direction": "out", "account_id": MAIN, "amount": "5000"}
    body |= {"recurrence": "one_off", "first_date": "2026-12-20"}
    client.post(f"{BASE}/planned-items", body, format="json", **key())
    scenario = client.post(f"{BASE}/scenarios", {"name": "Plan"}, format="json", **key()).json()
    flag = client.get(f"{BASE}/flags").json()["results"][0]
    return {"run": run["id"], "scenario": scenario["id"], "flag": flag["id"]}


@pytest.mark.parametrize("path", READS)
def test_other_household_reads_nothing(
    path: str, owner_client: APIClient, shortfall: Any, other_household: Any
) -> None:
    seed(owner_client)
    other = APIClient()
    other.force_authenticate(other_household["owner"])
    tenancy.activate_tenant(other_household["tenant"].id)
    response = other.get(f"{BASE}{path}")
    text = response.content.decode()
    assert response.status_code in (200, 404), text
    for secret in (MAIN, "Course", "Plan", "obligation:rent", "50000"):
        assert secret not in text
    if response.status_code == 200 and isinstance(response.json(), dict):
        assert not response.json().get("results")


def test_other_household_cannot_reach_a_run_flag_or_scenario(
    owner_client: APIClient, shortfall: Any, other_household: Any
) -> None:
    ids = seed(owner_client)
    other = APIClient()
    other.force_authenticate(other_household["owner"])
    tenancy.activate_tenant(other_household["tenant"].id)
    for path in (
        f"/runs/{ids['run']}",
        f"/flags/{ids['flag']}",
        f"/scenarios/{ids['scenario']}",
        f"/scenarios/{ids['scenario']}/comparison",
        f"/scenarios/{uuid.uuid4()}",
    ):
        assert other.get(f"{BASE}{path}").status_code in (403, 404), path
    gone = other.patch(f"{BASE}/scenarios/{ids['scenario']}", {"note": "x"}, format="json", **key())
    assert gone.status_code in (403, 404)

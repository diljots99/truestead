"""T023, T081: another household and a member without loan visibility see nothing (SC-007)."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.common import tenancy
from pfm.identity.application.membership import add_member
from tests.conftest import make_user
from tests.integration.loans.conftest import actor, audit, bank, folks, make_loan  # noqa: F401

pytestmark = pytest.mark.django_db
BASE = "/api/v1/optimizer"
SECRETS = ("Sample personal loan", "Car loan", "2295000")


def key() -> dict[str, str]:
    return {"HTTP_IDEMPOTENCY_KEY": str(uuid.uuid4())}


@pytest.fixture
def seeded(owner_client: APIClient, make_loan: Any) -> dict[str, str]:  # noqa: F811
    make_loan()
    analysis = owner_client.post(
        f"{BASE}/analyses",
        {"title": "Mine", "request": {"mode": "lump_sum", "amount": "100000"}},
        format="json",
        **key(),
    ).json()
    loan_id = analysis["result"]["loan_costs"][0]["loan_id"]
    plan = owner_client.post(
        f"{BASE}/plans",
        {
            "name": "Mine",
            "analysis_id": analysis["id"],
            "items": [{"loan_id": loan_id, "planned_amount": "1000"}],
        },
        format="json",
        **key(),
    ).json()
    return {"analysis": analysis["id"], "plan": plan["id"]}


def stranger(other_household: Any) -> APIClient:
    client = APIClient()
    client.force_authenticate(other_household["owner"])
    tenancy.activate_tenant(other_household["tenant"].id)
    return client


def member_client(household: Any) -> APIClient:
    user = make_user("member-no-loans@example.test")
    add_member(user, "Member")
    client = APIClient()
    client.force_authenticate(user)
    return client


def no_secret(response: Any) -> None:
    text = response.content.decode()
    for secret in SECRETS:
        assert secret not in text, secret


LISTS = ["/capacity", "/loan-costs", "/analyses", "/plans", "/settings", "/tax-inputs"]


@pytest.mark.parametrize("path", LISTS)
def test_other_household_reads_nothing(
    path: str, seeded: Any, other_household: Any, owner_client: APIClient
) -> None:
    response = stranger(other_household).get(f"{BASE}{path}")
    assert response.status_code == 200, response.content
    no_secret(response)
    body = response.json()
    if isinstance(body, dict) and "results" in body:
        assert body["results"] == []
    if isinstance(body, dict) and "loan_costs" in body:
        assert body["loan_costs"] == []


def test_other_household_cannot_reach_or_change_anything_by_id(
    seeded: Any, household: Any, other_household: Any, owner_client: APIClient
) -> None:
    client = stranger(other_household)
    a, p = seeded["analysis"], seeded["plan"]
    for response in (
        client.get(f"{BASE}/analyses/{a}"),
        client.get(f"{BASE}/analyses/{a}/recomputation"),
        client.delete(f"{BASE}/analyses/{a}"),
        client.post(f"{BASE}/analyses/{a}/restoration"),
        client.get(f"{BASE}/plans/{p}"),
        client.patch(f"{BASE}/plans/{p}", {"name": "x"}, format="json"),
    ):
        assert response.status_code == 404, response.content
        no_secret(response)
    made = client.post(
        f"{BASE}/plans",
        {
            "name": "P",
            "analysis_id": a,
            "items": [{"loan_id": str(uuid.uuid4()), "planned_amount": "1"}],
        },
        format="json",
        **key(),
    )
    assert made.status_code == 404
    tenancy.activate_tenant(household["tenant"].id)
    assert owner_client.get(f"{BASE}/analyses/{a}").status_code == 200


def test_a_member_without_the_loan_sees_no_loans_and_no_saved_work(
    seeded: Any, household: Any
) -> None:
    client = member_client(household)
    costs = client.get(f"{BASE}/loan-costs").json()
    assert costs["loan_costs"] == []
    capacity = client.get(f"{BASE}/capacity")
    assert capacity.status_code == 200
    evaluated = client.post(
        f"{BASE}/evaluations", {"mode": "lump_sum", "amount": "1000"}, format="json"
    )
    no_secret(evaluated)
    assert client.get(f"{BASE}/analyses").json()["results"] == []
    assert client.get(f"{BASE}/plans").json()["results"] == []
    for response in (
        client.get(f"{BASE}/analyses/{seeded['analysis']}"),
        client.get(f"{BASE}/plans/{seeded['plan']}"),
        client.delete(f"{BASE}/analyses/{seeded['analysis']}"),
    ):
        assert response.status_code == 404
        no_secret(response)
    saved = client.post(
        f"{BASE}/analyses",
        {"title": "Theirs", "request": {"mode": "lump_sum", "amount": "1000"}},
        format="json",
        **key(),
    )
    assert saved.status_code in (201, 422)
    if saved.status_code == 201:
        assert len(client.get(f"{BASE}/analyses").json()["results"]) == 1

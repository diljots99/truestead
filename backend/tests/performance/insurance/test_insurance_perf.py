"""T111: 40 policies: list, coverage view and daily evaluation stay inside budget."""

from __future__ import annotations

import time
from typing import Any

import pytest

from pfm.identity.infrastructure.models import Membership
from pfm.insurance.application import evaluation
from tests.support import insurance as ins

pytestmark = [pytest.mark.performance, pytest.mark.django_db]


@pytest.fixture
def forty(owner_client: Any, household: Any) -> None:
    owner = Membership.objects.get(user=household["owner"]).person_id
    for n in range(40):
        body = ins.policy_body(owner, number=f"POL-{n:04d}-0000", plan_name=f"Plan {n}")
        assert ins.post(owner_client, "/policies", body).status_code == 201


def test_policy_list_with_40_policies_under_one_second(owner_client: Any, forty: None) -> None:
    ins.get(owner_client, "/policies")  # warm the caches
    start = time.perf_counter()
    response = ins.get(owner_client, "/policies")
    elapsed = time.perf_counter() - start
    assert response.status_code == 200 and len(response.data["items"]) == 40
    assert elapsed < 1.0


def test_coverage_view_under_one_second(owner_client: Any, forty: None) -> None:
    ins.get(owner_client, "/coverage")
    start = time.perf_counter()
    response = ins.get(owner_client, "/coverage")
    elapsed = time.perf_counter() - start
    assert response.status_code == 200
    assert elapsed < 1.0


def test_daily_evaluation_of_40_policies_under_30_seconds(forty: None) -> None:
    start = time.perf_counter()
    evaluation.evaluate()
    assert time.perf_counter() - start < 30.0

"""Payee routes read aliases in a fixed number of queries (a real household has thousands)."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.categorisation.infrastructure.models import Payee, PayeeAlias

pytestmark = pytest.mark.django_db

# the per-request floor (session, user, membership, household) plus the payee reads
MAX_QUERIES = 14


def _payees(count: int) -> list[Payee]:
    made = []
    for n in range(count):
        payee = Payee.objects.create(name=f"Store {n:03d}")
        for kind, value in (("name", f"store {n}"), ("vpa", f"store{n}@upi"), ("name", f"st {n}")):
            PayeeAlias.objects.create(payee=payee, kind=kind, value_normalised=value + kind)
        made.append(payee)
    return made


def test_the_payee_list_does_not_query_per_payee(
    owner_client: APIClient, household: Any, django_assert_max_num_queries: Any
) -> None:
    made = _payees(40)
    merged = Payee.objects.create(name="Merged away", merged_into=made[0])
    with django_assert_max_num_queries(MAX_QUERIES):
        response = owner_client.get("/api/v1/payees")
    rows = response.json()["results"]
    assert response.status_code == 200
    assert [r["name"] for r in rows] == sorted(p.name for p in made)  # merged ones stay out
    assert str(merged.id) not in {r["id"] for r in rows}
    assert len(rows[0]["aliases"]) == 3 and rows[0]["person_id"] is None


def test_the_payee_detail_reads_one_payee(
    owner_client: APIClient, household: Any, django_assert_max_num_queries: Any
) -> None:
    made = _payees(40)
    with django_assert_max_num_queries(MAX_QUERIES):
        response = owner_client.get(f"/api/v1/payees/{made[7].id}")
    body = response.json()
    assert response.status_code == 200
    assert body["id"] == str(made[7].id) and len(body["aliases"]) == 3


def test_an_unknown_or_merged_payee_is_not_found(owner_client: APIClient, household: Any) -> None:
    made = _payees(2)
    Payee.objects.filter(id=made[1].id).update(merged_into=made[0])
    for payee_id in (uuid.uuid4(), made[1].id):
        assert owner_client.get(f"/api/v1/payees/{payee_id}").status_code == 404

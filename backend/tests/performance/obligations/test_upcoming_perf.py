# ruff: noqa: F811
"""T142: Upcoming for 200 occurrences under 500 ms of API time; matching under 5 s after a commit."""

from __future__ import annotations

import time

import pytest

from tests.integration.obligations.conftest import bank, call, folks, money, new_obligation, spend  # noqa: F401
from tests.integration.obligations.test_features_api import occs

pytestmark = [pytest.mark.performance, pytest.mark.django_db]


def test_upcoming_with_200_occurrences_is_fast(owner_client, folks) -> None:
    for n in range(40):
        new_obligation(
            owner_client,
            folks,
            payee=f"Biller {n}",
            terms={"schedule_kind": "weekly", "anchor_date": "2026-12-05"},
        )
    call(owner_client, "get", "/upcoming", {"horizon_days": 365})  # warm the caches
    start = time.perf_counter()
    response = call(owner_client, "get", "/upcoming", {"horizon_days": 365})
    elapsed = time.perf_counter() - start
    assert response.status_code == 200
    assert elapsed < 0.5


def test_matching_after_a_commit_is_quick(owner_client, folks, bank) -> None:
    ob = new_obligation(owner_client, folks, payee="City Power")
    first = occs(owner_client, ob["id"])[0]
    start = time.perf_counter()
    spend(owner_client, bank, "2026-11-30", "1200.00", "City Power")
    d = call(owner_client, "get", f"/occurrences/{first['id']}").json()
    elapsed = time.perf_counter() - start
    assert d["matches"] or d["proposals"]
    assert elapsed < 5.0

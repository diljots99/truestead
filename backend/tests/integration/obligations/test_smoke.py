from __future__ import annotations

import pytest

from tests.integration.obligations.conftest import call, new_obligation, spend

pytestmark = pytest.mark.django_db


def test_create_list_upcoming_and_match(owner_client, folks, bank) -> None:
    ob = new_obligation(owner_client, folks)
    assert ob["payee_label"] == "City Power"
    up = call(owner_client, "get", "/upcoming", {"horizon_days": 60})
    assert up.status_code == 200, up.json()
    assert up.json()["items"], up.json()
    spend(owner_client, bank, "2026-11-30", "1200.00", "City Power")
    detail = call(owner_client, "get", f"/occurrences/{up.json()['items'][0]['id']}")
    assert detail.status_code == 200, detail.json()

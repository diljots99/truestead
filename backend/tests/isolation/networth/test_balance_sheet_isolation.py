"""T024: other tenant, member requesting household, member sees only their own share."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.common import tenancy
from tests.integration.accounts.conftest import inr

pytestmark = pytest.mark.django_db
BASE = "/api/v1/dashboard"
ENDPOINTS = [
    "",
    "/balance-sheet",
    "/unknowns",
    "/freshness",
    "/liquidity",
    "/cash-flow",
    "/cash-flow/2026-11",
    "/history",
    "/forecast-tile",
    "/lines/assets.bank_and_cash",
]


@pytest.mark.parametrize("path", ENDPOINTS)
def test_other_household_never_sees_these_figures(
    path: str, owner_client: Any, register: Any, other_household: Any
) -> None:
    register(nickname="Secret", opening_balance=inr("123456.00"))
    other = APIClient()
    other.force_authenticate(other_household["owner"])
    tenancy.activate_tenant(other_household["tenant"].id)
    r = other.get(f"{BASE}{path}")
    assert "123456" not in r.content.decode() and "Secret" not in r.content.decode()


@pytest.mark.parametrize("path", ["", "/balance-sheet", "/liquidity", "/freshness", "/unknowns"])
def test_member_asking_for_household_gets_403(path: str, member: Any) -> None:
    client, _ = member
    r = client.get(f"{BASE}{path}", {"scope": "household"})
    assert r.status_code == 403 and r.json()["code"] == "not_visible"


def test_member_sees_only_accounts_linked_to_them(
    member: Any, owner_client: Any, register: Any, folks: dict[str, Any]
) -> None:
    client, membership = member
    register(nickname="Owners only", opening_balance=inr("900.00"))
    body = client.get(f"{BASE}/balance-sheet").json()
    assert body["nothing_recorded"] and body["asset_lines"] == []
    register(
        nickname="Shared",
        institution_code="SBI",
        last4="7777",
        opening_balance=inr("300.00"),
        holders=[
            {"person_id": str(membership.person_id), "legal_pct": "50", "responsibility_pct": "50"},
            {"person_id": str(folks["owner"]), "legal_pct": "50", "responsibility_pct": "50"},
        ],
    )
    body = client.get(f"{BASE}/balance-sheet").json()
    assert body["net_worth"]["amount"] == "150.00"
    assert "Owners only" not in str(body)
    assert (
        "Owners only"
        not in client.get(f"{BASE}/lines/assets.bank_and_cash.bank_account").content.decode()
    )

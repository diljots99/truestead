"""T071: equal parameters and no new facts give equal bodies apart from generated_at; shares
resolve as of the date."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from pfm.identity.application.membership import actor_for
from pfm.networth.application import dashboard
from pfm.networth.application.context import build_context
from tests.integration.accounts.conftest import inr

pytestmark = pytest.mark.django_db


def body(household: Any, **kw: Any) -> dict[str, Any]:
    ctx = build_context(
        actor_for(household["owner"].pk), kw.get("scope"), kw.get("basis"), kw.get("as_of")
    )
    out = dashboard.dashboard(ctx)
    out.pop("generated_at")
    return out


@pytest.mark.parametrize("as_of", [None, dt.date(2026, 5, 31), dt.date(2026, 10, 31)])
@pytest.mark.parametrize("basis", ["responsibility", "legal"])
def test_same_parameters_same_body(
    household: Any, register: Any, folks: dict[str, Any], as_of: Any, basis: str
) -> None:
    register(
        nickname="Joint",
        opening_balance=inr("1000.00"),
        holders=[
            {"person_id": str(folks["owner"]), "legal_pct": "40", "responsibility_pct": "60"},
            {"person_id": str(folks["spouse"]), "legal_pct": "60", "responsibility_pct": "40"},
        ],
    )
    first = body(household, as_of=as_of, basis=basis)
    assert body(household, as_of=as_of, basis=basis) == first


def test_past_view_uses_the_shares_in_force_that_day(
    household: Any, register: Any, folks: dict[str, Any], owner_client: Any
) -> None:
    created = register(
        nickname="Joint",
        open_date="2026-01-01",
        opening_balance=inr("1000.00"),
        holders=[{"person_id": str(folks["owner"]), "legal_pct": "100"}],
    ).json()
    r = owner_client.post(
        f"/api/v1/financial-accounts/{created['id']}/holdings",
        {
            "effective_from": "2026-09-01",
            "reason": "joint holder added",
            "shares": [
                {"person_id": str(folks["owner"]), "legal_pct": "50"},
                {"person_id": str(folks["spouse"]), "legal_pct": "50"},
            ],
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="nw-holding-version-0001",
    )
    assert r.status_code in (200, 201), r.content
    before = body(household, scope=str(folks["owner"]), as_of=dt.date(2026, 8, 31))
    after = body(household, scope=str(folks["owner"]), as_of=dt.date(2026, 11, 30))
    assert before["balance_sheet"]["net_worth"]["amount"] == "1000.00"
    assert after["balance_sheet"]["net_worth"]["amount"] == "500.00"

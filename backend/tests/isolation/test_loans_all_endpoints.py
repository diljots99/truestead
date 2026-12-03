"""T114, T029, T044, T057, T071, T094, T105: every loan endpoint refuses another household."""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.urls import get_resolver
from rest_framework.test import APIClient

from pfm.common import tenancy
from tests.integration.loans import conftest as loans_conftest
from tests.integration.loans.test_api import call, new_loan

pytestmark = pytest.mark.django_db
folks = loans_conftest.folks
bank = loans_conftest.bank


def loan_routes() -> list[str]:
    from pfm.loans.api import urls

    return [str(p.pattern) for p in urls.urlpatterns]  # type: ignore[attr-defined]


def fill(route: str, loan_id: str) -> str:
    out = route.replace("<uuid:loan_id>", loan_id)
    for name in ("soa_id", "row_id", "repayment_id", "pledge_id"):
        out = out.replace(f"<uuid:{name}>", str(uuid.uuid4()))
    return "/" + out


def test_every_loan_route_refuses_a_stranger(
    owner_client: APIClient,
    folks: dict[str, Any],
    bank: dict[str, Any],
    other_household: Any,
    household: Any,
) -> None:
    loan = new_loan(owner_client, folks, bank)
    stranger = APIClient()
    stranger.force_authenticate(other_household["owner"])
    tenancy.activate_tenant(other_household["tenant"].id)
    seen = 0
    for route in loan_routes():
        if route in (
            "loans",
            "loans/totals",
            "loan-settings",
            "calculators/part-payment",
            "calculators/foreclosure",
        ):
            continue
        url = fill(route, loan["id"])
        for method in ("get", "post"):
            response = call(stranger, method, url)
            assert response.status_code in (403, 404, 405, 422), (
                route,
                method,
                response.status_code,
            )
            assert "2295000" not in str(response.content)
            seen += 1
    assert seen > 40
    assert call(
        stranger, "post", "/calculators/foreclosure", {"loan_id": loan["id"]}
    ).status_code in (404, 422)
    assert call(stranger, "get", "/loans/totals").json()["total_outstanding"]["amount"] == "0.00"
    tenancy.activate_tenant(household["tenant"].id)
    assert get_resolver() is not None

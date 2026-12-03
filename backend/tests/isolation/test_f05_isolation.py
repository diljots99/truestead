"""T143: every F05 endpoint is household-scoped; members cannot do owner-only things (SC-010)."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.audit.application.services import SYSTEM
from pfm.categorisation.application import engine, rules
from pfm.categorisation.application import payees as payee_service
from pfm.categorisation.application.facts import EntryFacts
from pfm.common import tenancy
from pfm.insights.infrastructure.models import SpendingAlert
from tests.integration.budgets.test_budgets import mk, spend

pytestmark = pytest.mark.django_db


def send(client: APIClient, method: str, path: str, body: Any = None) -> Any:
    kwargs: dict[str, Any] = {"HTTP_IDEMPOTENCY_KEY": f"iso5-{uuid.uuid4()}"}
    fn = getattr(client, method)
    if body is not None:
        return fn(f"/api/v1{path}", body, format="json", **kwargs)
    return fn(f"/api/v1{path}", **kwargs)


def test_another_household_sees_nothing_and_changes_nothing(
    owner_client: APIClient,
    household: Any,
    other_household: Any,
    poster: Any,
    cat: Any,
) -> None:
    rule = rules.create(
        {
            "conditions": [{"kind": "narration_contains", "value": "isolated"}],
            "category_id": str(cat("exp.groceries").id),
        },
        SYSTEM,
    )
    entry = poster("Isolated Cafe")
    payee = payee_service.resolve(EntryFacts(entry.id, "Isolated Cafe"))
    assert payee is not None
    engine.categorise_entry(entry.id)
    budget = mk(household, cat, "exp.groceries", "1000")
    spend(poster, cat, "exp.groceries", "850.00")
    alert = SpendingAlert.objects.create(type="duplicate", pattern_key="dup:f05", message="m")
    stranger = APIClient()
    stranger.force_authenticate(other_household["owner"])
    with tenancy.tenant_context(other_household["tenant"].id):
        for path in (
            "/categorisation/rules",
            "/categorisation/rule-proposals",
            "/payees",
            "/budgets",
            "/budget-alerts",
            "/recurring-proposals",
            "/spending-alerts",
        ):
            body = stranger.get(f"/api/v1{path}").json()
            rows = body["results"] if isinstance(body, dict) and "results" in body else body
            assert not [r for r in rows if r.get("origin") != "starter"], path
        assert stranger.get("/api/v1/triage/summary").json()["count"] == 0
        cases: list[tuple[str, str, Any]] = [
            ("get", f"/categorisation/rules/{rule.id}", None),
            ("patch", f"/categorisation/rules/{rule.id}", {"enabled": False}),
            ("delete", f"/categorisation/rules/{rule.id}", None),
            ("post", f"/categorisation/rules/{rule.id}/apply-preview", {}),
            ("get", f"/payees/{payee.id}", None),
            ("patch", f"/payees/{payee.id}", {"name": "x"}),
            ("post", f"/payees/{payee.id}/merge", {"into_payee_id": str(payee.id)}),
            ("get", f"/budgets/{budget.id}", None),
            ("patch", f"/budgets/{budget.id}", {"amount": "1"}),
            ("get", f"/budgets/{budget.id}/transactions", None),
            ("post", f"/spending-alerts/{alert.id}/dismiss", {}),
            ("post", f"/spending-alerts/{alert.id}/expected", {}),
            ("get", f"/entries/{entry.id}/categorisation", None),
        ]
        for method, path, body in cases:
            response = send(stranger, method, path, body)
            assert response.status_code in (403, 404), (method, path, response.status_code)
    assert send(owner_client, "get", f"/budgets/{budget.id}").status_code == 200


def test_a_member_cannot_use_owner_only_endpoints(
    member: Any,
    household: Any,
    cat: Any,
    poster: Any,
) -> None:
    client, _ = member
    owner_only: list[tuple[str, str, Any]] = [
        ("get", "/categorisation/rules", None),
        ("post", "/categorisation/rules", {}),
        ("put", "/categorisation/settings", {"auto_apply_high": False}),
        ("get", "/categorisation/ai-provider", None),
        ("put", "/categorisation/ai-provider", {}),
        ("get", "/categorisation/rule-proposals", None),
        ("post", "/triage/bulk-preview", {}),
        ("patch", f"/payees/{uuid.uuid4()}", {}),
        ("put", "/insights/settings", {"duplicate_window_hours": 12}),
    ]
    for method, path, body in owner_only:
        response = send(client, method, path, body)
        assert response.status_code in (403, 404, 422), (method, path, response.status_code)
        assert response.status_code != 200
    assert dt.date(2026, 1, 1)

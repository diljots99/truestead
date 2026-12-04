"""Edges of the application layer: unknown tax, closed plans, defaults and failing ports."""

from __future__ import annotations

import uuid
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from rest_framework.test import APIClient

from pfm.health.application import compute as health_compute
from pfm.optimizer.application import analyses, snapshot
from pfm.optimizer.application.errors import Invalid
from pfm.optimizer.domain.model import SimulationUnavailable
from pfm.optimizer.infrastructure.adapters.debt_health import DebtHealthSource
from pfm.optimizer.infrastructure.adapters.loan_simulator import LoanSimulator
from tests.unit.optimizer import fakes as f

pytestmark = pytest.mark.django_db
BASE = "/api/v1/optimizer"


def key() -> dict[str, str]:
    return {"HTTP_IDEMPOTENCY_KEY": str(uuid.uuid4())}


def test_a_home_loan_without_tax_inputs_is_flagged_then_resolved(
    owner_client: APIClient, make_loan: Any, household: Any
) -> None:
    make_loan(kind="home", nickname="Home")
    first = owner_client.get(f"{BASE}/loan-costs").json()
    assert "unknown_tax" in first["flags"]
    person = owner_client.get(f"{BASE}/capacity")  # warm: no tax needed for capacity
    assert person.status_code == 200
    from pfm.identity.application.membership import actor_for

    me = str(actor_for(household["owner"].pk).person_id)
    entry = {
        "person_id": me,
        "assessment_year": "2027-28",
        "regime": "old",
        "marginal_rate": "0.30",
    }
    assert owner_client.put(f"{BASE}/tax-inputs", entry, format="json").status_code == 200
    older = {**entry, "assessment_year": "2026-27", "regime": "new"}
    assert owner_client.put(f"{BASE}/tax-inputs", older, format="json").status_code == 200
    second = owner_client.get(f"{BASE}/loan-costs").json()
    assert "unknown_tax" not in second["flags"]
    assert second["loan_costs"][0]["tax_effect"] in ("applied", "not_applicable")


def test_evaluation_needs_a_mode(owner_client: APIClient, household: Any) -> None:
    response = owner_client.post(f"{BASE}/evaluations", {"amount": "1"}, format="json")
    assert response.status_code == 422 and "mode" in response.json()["detail"]


def test_saving_needs_a_title(household: Any, actor: Any, audit: Any) -> None:
    with pytest.raises(Invalid):
        analyses.save(actor, audit, "  ", {"mode": "lump_sum", "amount": "1"})


def test_a_closed_plan_stays_readable_and_a_note_only_edit_works(
    owner_client: APIClient, make_loan: Any
) -> None:
    make_loan()
    analysis = owner_client.post(
        f"{BASE}/analyses",
        {"title": "A", "request": {"mode": "lump_sum", "amount": "100000"}},
        format="json",
        **key(),
    ).json()
    loan_id = analysis["result"]["loan_costs"][0]["loan_id"]
    item = [{"loan_id": loan_id, "planned_amount": "1000"}]
    plan = owner_client.post(
        f"{BASE}/plans",
        {"name": "P", "analysis_id": analysis["id"], "items": item},
        format="json",
        **key(),
    ).json()
    assert plan["remind"] is False
    url = f"{BASE}/plans/{plan['id']}"
    assert owner_client.patch(url, {"items": item}, format="json").status_code == 200
    assert owner_client.patch(url, {"remind": True}, format="json").json()["remind"] is False
    assert owner_client.patch(url, {"status": "abandoned"}, format="json").status_code == 200
    shown = owner_client.get(url).json()
    assert shown["status"] == "abandoned"
    with_extra = owner_client.post(
        f"{BASE}/plans",
        {"name": "Q", "analysis_id": analysis["id"], "items": item, "monthly_extra": "100"},
        format="json",
        **key(),
    ).json()
    same = owner_client.patch(f"{BASE}/plans/{with_extra['id']}", {"remind": True}, format="json")
    assert same.json()["remind"] is True


def test_unknown_data_is_not_aged() -> None:
    loan = f.make_loan("x", "100000", "10", 12, data_status="unknown")
    assert snapshot._aged(loan, f.AS_OF) is loan


def test_the_loan_simulator_reports_unworkable_loans() -> None:
    state = f.sim_state("100000", "10", 12)
    state["terms"][0]["tenure_months"] = None
    with pytest.raises(SimulationUnavailable):
        LoanSimulator().simulate(state, [], "tenure")


def test_debt_health_without_inputs_is_unavailable(
    monkeypatch: pytest.MonkeyPatch, household: Any, actor: Any
) -> None:
    from pfm.health.domain.types import Key

    component = SimpleNamespace(key=Key.DEBT, outcome=SimpleNamespace(inputs=[]))
    monkeypatch.setattr(
        health_compute,
        "compute",
        lambda q, s: SimpleNamespace(total=SimpleNamespace(components=[component])),
    )
    result = DebtHealthSource().health(actor, f.AS_OF)
    assert result.status == "unavailable" and result.reason


def test_debt_health_with_inputs_is_current(
    monkeypatch: pytest.MonkeyPatch, household: Any, actor: Any
) -> None:
    from pfm.health.domain.types import Key

    inputs = [
        SimpleNamespace(key="emi_3m", value="30000"),
        SimpleNamespace(key="income_3m", value="300000"),
    ]
    component = SimpleNamespace(key=Key.DEBT, outcome=SimpleNamespace(inputs=inputs))
    monkeypatch.setattr(
        health_compute,
        "compute",
        lambda q, s: SimpleNamespace(total=SimpleNamespace(components=[component])),
    )
    result = DebtHealthSource().health(actor, f.AS_OF)
    assert result.status == "current"


def test_the_sample_household_loads(capsys: pytest.CaptureFixture[str]) -> None:
    from io import StringIO

    out = StringIO()
    call_command("load_f13_fixtures", "--sample", stdout=out)
    assert '"capacity": "200310.00"' in out.getvalue()
    with pytest.raises(CommandError):
        call_command("load_f13_fixtures")
    assert Decimal("200310.00")

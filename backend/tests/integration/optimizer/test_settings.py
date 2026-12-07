"""Settings, request defaults and the interim tax inputs (US6 and the F14 hand-over)."""

from __future__ import annotations

import dataclasses
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.optimizer.application import ports as ports_mod
from pfm.optimizer.domain.model import Tax, TaxPerson
from pfm.optimizer.infrastructure.adapters import default_ports

pytestmark = pytest.mark.django_db
BASE = "/api/v1/optimizer"
WEIGHTS = {
    "interest_saved": "0.4",
    "debt_free_date": "0.2",
    "emi_freed": "0.2",
    "loans_closed": "0.1",
    "liquidity_kept": "0.1",
}


@pytest.fixture(autouse=True)
def _reset() -> Iterator[None]:
    yield
    ports_mod.set_ports(None)


def test_every_setting_round_trips(owner_client: APIClient, household: Any) -> None:
    body = {
        "objective_weights": WEIGHTS,
        "default_source_account_ids": [str(uuid.uuid4())],
        "default_alternative_return": "0.065",
        "rollover_assumed": False,
    }
    saved = owner_client.put(f"{BASE}/settings", body, format="json")
    assert saved.status_code == 200, saved.content
    again = owner_client.get(f"{BASE}/settings").json()
    assert again["rollover_assumed"] is False
    assert again["default_alternative_return"] == "0.065000"
    cleared = owner_client.put(
        f"{BASE}/settings",
        {
            "objective_weights": None,
            "default_source_account_ids": None,
            "default_alternative_return": None,
        },
        format="json",
    )
    assert cleared.status_code == 200
    assert cleared.json()["objective_weights"] is None


@pytest.mark.parametrize(
    "body",
    [
        {"objective_weights": {"interest_saved": "1"}},
        {"objective_weights": {**WEIGHTS, "emi_freed": "0.9"}},
        {"objective_weights": {**WEIGHTS, "emi_freed": "-0.2", "loans_closed": "0.5"}},
        {"default_source_account_ids": "x"},
        {"default_source_account_ids": ["nope"]},
        {"default_alternative_return": "2"},
        {"default_alternative_return": "abc"},
        {"rollover_assumed": "yes"},
    ],
)
def test_bad_settings(owner_client: APIClient, household: Any, body: Any) -> None:
    assert owner_client.put(f"{BASE}/settings", body, format="json").status_code == 422


def test_settings_drive_the_defaults_of_an_evaluation(
    owner_client: APIClient, make_loan: Any
) -> None:
    make_loan()
    owner_client.put(
        f"{BASE}/settings",
        {
            "objective_weights": WEIGHTS,
            "default_alternative_return": "0.07",
            "rollover_assumed": False,
        },
        format="json",
    )
    out = owner_client.post(
        f"{BASE}/evaluations", {"mode": "lump_sum", "amount": "100000"}, format="json"
    ).json()
    assert out["strategies"]


@pytest.mark.parametrize(
    "body",
    [
        {"mode": "lump_sum", "amount": 1.5},
        {"mode": "lump_sum", "amount": True},
        {"mode": "lump_sum", "amount": "NaN"},
        {"mode": "lump_sum", "amount": "1", "allocation_override": ["x"]},
        {"mode": "lump_sum", "amount": "1", "owner_order": "x"},
        {"mode": "lump_sum", "amount": "1", "source_account_ids": ["nope"]},
        {"mode": "lump_sum", "amount": "1", "source_account_ids": "x"},
    ],
)
def test_bad_request_shapes(owner_client: APIClient, household: Any, body: Any) -> None:
    assert owner_client.post(f"{BASE}/evaluations", body, format="json").status_code == 422


def test_request_options_are_read(owner_client: APIClient, make_loan: Any) -> None:
    loan, _ = make_loan()
    body = {
        "mode": "lump_sum",
        "amount": {"amount": "100000", "currency": "INR"},
        "owner_order": [str(loan.id)],
        "objective_weights": WEIGHTS,
        "alternative_return": "0.07",
        "rollover": False,
        "include_legal_view": True,
        "allocation_override": [
            {"loan_id": str(loan.id), "amount": "50000", "option": "reduce_emi"}
        ],
    }
    response = owner_client.post(f"{BASE}/evaluations", body, format="json")
    assert response.status_code == 200, response.content


def test_default_source_accounts_apply(owner_client: APIClient, make_loan: Any) -> None:
    make_loan()
    owner_client.put(
        f"{BASE}/settings", {"default_source_account_ids": [str(uuid.uuid4())]}, format="json"
    )
    response = owner_client.post(
        f"{BASE}/evaluations", {"mode": "lump_sum", "amount": "100000"}, format="json"
    )
    assert response.status_code == 200, response.content


def test_tax_planner_owns_the_inputs_once_it_exists(
    owner_client: APIClient, household: Any
) -> None:
    class PlannerTax:
        owns_inputs = True

        def tax(self, as_of: Any) -> Tax:
            person = TaxPerson(str(uuid.uuid4()), "old", None, None)
            return Tax((person,), (), "v", "f14")

    ports_mod.set_ports(dataclasses.replace(default_ports(), tax=PlannerTax()))
    listed = owner_client.get(f"{BASE}/tax-inputs").json()
    assert listed[0]["source"] == "f14"
    response = owner_client.put(f"{BASE}/tax-inputs", {"regime": "old"}, format="json")
    assert response.status_code == 409
    assert response.json()["code"] == "superseded_by_tax_planner"


def test_tax_input_updates_in_place(owner_client: APIClient, household: Any) -> None:
    entry = {"person_id": str(uuid.uuid4()), "assessment_year": "2027-28", "regime": "new"}
    owner_client.put(f"{BASE}/tax-inputs", entry, format="json")
    edited = {
        **entry,
        "regime": "old",
        "marginal_rate": "0.20",
        "remaining_80c": "50000",
        "note": "n",
    }
    assert owner_client.put(f"{BASE}/tax-inputs", edited, format="json").status_code == 200
    assert len(owner_client.get(f"{BASE}/tax-inputs").json()) == 1
    for bad in (
        {**entry, "remaining_80c": "-1"},
        {**entry, "note": "x" * 501},
        {**entry, "person_id": "x"},
    ):
        assert owner_client.put(f"{BASE}/tax-inputs", bad, format="json").status_code == 422

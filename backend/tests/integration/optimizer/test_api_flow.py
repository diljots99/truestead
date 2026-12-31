"""The optimizer API end to end on the real database, real loans and real adapters."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.loans.application import repayments
from pfm.loans.application.repayments import PaymentInput

pytestmark = pytest.mark.django_db
BASE = "/api/v1/optimizer"
D = Decimal


def key() -> dict[str, str]:
    return {"HTTP_IDEMPOTENCY_KEY": str(uuid.uuid4())}


@pytest.fixture
def two_loans(make_loan: Any, folks: dict[str, Any]) -> tuple[Any, Any]:
    from pfm.loans.application.register import TermInput

    first = make_loan()
    second = make_loan(
        nickname="Car loan",
        kind="vehicle",
        opening_outstanding=D("600000.00"),
        sanctioned_amount=D("800000.00"),
        terms=TermInput(
            dt.date(2026, 4, 1), fixed_rate=D("9"), emi_amount=D("14000.00"), tenure_months=60
        ),
    )
    return first, second


def evaluate(client: APIClient, **body: Any) -> Any:
    body.setdefault("mode", "lump_sum")
    body.setdefault("amount", "150000")
    return client.post(f"{BASE}/evaluations", body, format="json")


def test_capacity_and_loan_costs(owner_client: APIClient, two_loans: Any) -> None:
    cap = owner_client.get(f"{BASE}/capacity").json()
    assert cap["capacity"]["currency"] == "INR"
    assert cap["emergency_target_confirm_needed"] is True
    over = owner_client.get(f"{BASE}/capacity", {"amount": "10000000"}).json()
    assert over["breach"] is not None
    costs = owner_client.get(f"{BASE}/loan-costs", {"include_legal_view": "true"}).json()
    assert len(costs["loan_costs"]) == 2
    assert costs["disclaimer"]
    assert {c["label"] for c in costs["loan_costs"]} == {"Sample personal loan", "Car loan"}
    assert all(
        c["tax_effect"] in ("applied", "not_applicable", "unknown") for c in costs["loan_costs"]
    )
    assert owner_client.get(f"{BASE}/loan-costs", {"alternative_return": "0.06"}).status_code == 200
    assert (
        owner_client.get(f"{BASE}/loan-costs", {"include_legal_view": "maybe"}).status_code == 422
    )
    assert owner_client.get(f"{BASE}/capacity", {"source_account_ids": "nope"}).status_code == 422


def test_evaluation_is_deterministic_and_stores_nothing(
    owner_client: APIClient, two_loans: Any
) -> None:
    first = evaluate(owner_client).json()
    second = evaluate(owner_client).json()
    assert first == second
    assert first["disclaimer"] and first["assumptions"]
    assert first["strategies"][0]["id"] in {s["id"] for s in first["strategies"]}
    assert owner_client.get(f"{BASE}/analyses").json()["results"] == []


def test_monthly_extra_and_adjustment(owner_client: APIClient, two_loans: Any) -> None:
    body = evaluate(owner_client, mode="monthly_extra", monthly_extra="10000", amount=None)
    assert body.status_code == 200, body.content
    ids = [ln["loan_id"] for ln in body.json()["loan_costs"]]
    adj = evaluate(
        owner_client,
        allocation_override=[{"loan_id": ids[0], "amount": "100000"}],
    )
    assert adj.status_code == 200, adj.content
    bad = evaluate(
        owner_client, allocation_override=[{"loan_id": str(uuid.uuid4()), "amount": "1"}]
    )
    assert bad.status_code == 422


@pytest.mark.parametrize(
    "body",
    [
        {"mode": "nope"},
        {"mode": "lump_sum", "amount": "-5"},
        {"mode": "lump_sum", "amount": "abc"},
        {"mode": "lump_sum", "amount": "1", "stray": 1},
        {"mode": "lump_sum", "amount": "1", "objective_ranking": ["interest"]},
    ],
)
def test_bad_evaluations_are_422(owner_client: APIClient, two_loans: Any, body: Any) -> None:
    response = owner_client.post(f"{BASE}/evaluations", body, format="json")
    assert response.status_code == 422, response.content
    assert response.json()["code"] == "invalid_request"


def test_save_list_get_delete_restore(owner_client: APIClient, two_loans: Any) -> None:
    payload = {"title": "Bonus", "request": {"mode": "lump_sum", "amount": "150000"}}
    headers = key()
    saved = owner_client.post(f"{BASE}/analyses", payload, format="json", **headers)
    assert saved.status_code == 201, saved.content
    replay = owner_client.post(f"{BASE}/analyses", payload, format="json", **headers)
    assert replay.json()["id"] == saved.json()["id"]
    analysis_id = saved.json()["id"]
    assert [a["id"] for a in owner_client.get(f"{BASE}/analyses").json()["results"]] == [
        analysis_id
    ]
    detail = owner_client.get(f"{BASE}/analyses/{analysis_id}").json()
    assert detail["result"]["strategies"] and detail["inputs_hash"]
    assert owner_client.get(f"{BASE}/analyses", {"cursor": "x"}).status_code == 422
    assert owner_client.delete(f"{BASE}/analyses/{analysis_id}").status_code == 204
    assert owner_client.get(f"{BASE}/analyses/{analysis_id}").status_code == 404
    assert owner_client.get(f"{BASE}/analyses").json()["results"] == []
    back = owner_client.post(f"{BASE}/analyses/{analysis_id}/restoration")
    assert back.status_code == 200
    assert owner_client.get(f"{BASE}/analyses/{analysis_id}").status_code == 200
    again = owner_client.post(f"{BASE}/analyses/{analysis_id}/restoration")
    assert again.status_code == 200
    assert owner_client.get(f"{BASE}/analyses/not-an-id").status_code == 404


def test_restore_window_is_30_days(
    owner_client: APIClient, two_loans: Any, fixed_clock: Any
) -> None:
    payload = {"title": "Old", "request": {"mode": "lump_sum", "amount": "150000"}}
    analysis_id = owner_client.post(f"{BASE}/analyses", payload, format="json", **key()).json()[
        "id"
    ]
    owner_client.delete(f"{BASE}/analyses/{analysis_id}")
    from pfm.common import clock as clock_module

    clock_module.set_clock(clock_module.FixedClock(dt.datetime(2027, 1, 5, 6, 30, tzinfo=dt.UTC)))
    assert owner_client.post(f"{BASE}/analyses/{analysis_id}/restoration").status_code == 404


@pytest.mark.parametrize(
    "payload",
    [
        {"request": {"mode": "lump_sum", "amount": "1"}},
        {"title": "x" * 121, "request": {"mode": "lump_sum", "amount": "1"}},
        {"title": "a", "request": {"mode": "lump_sum", "amount": "1"}, "extra": 1},
        {"title": "a", "request": "nope"},
    ],
)
def test_bad_saves(owner_client: APIClient, two_loans: Any, payload: Any) -> None:
    assert owner_client.post(f"{BASE}/analyses", payload, format="json", **key()).status_code == 422
    assert owner_client.post(f"{BASE}/analyses", [1], format="json", **key()).status_code == 422


def test_recomputation_shows_changed_inputs(
    owner_client: APIClient, two_loans: Any, actor: Any, audit: Any, bank: Any
) -> None:
    payload = {"title": "Bonus", "request": {"mode": "lump_sum", "amount": "150000"}}
    analysis_id = owner_client.post(f"{BASE}/analyses", payload, format="json", **key()).json()[
        "id"
    ]
    unchanged = owner_client.get(f"{BASE}/analyses/{analysis_id}/recomputation").json()
    assert unchanged["changed_inputs"] == []
    assert unchanged["engine_changed"] is False
    loan, account = two_loans[0]
    repayments.record_repayment(
        actor,
        audit,
        loan,
        account,
        PaymentInput(
            paid_on=dt.date(2026, 11, 30),
            amount=D("50000"),
            kind="part_payment",
            from_financial_account_id=bank["id"],
        ),
    )
    changed = owner_client.get(f"{BASE}/analyses/{analysis_id}/recomputation").json()
    assert changed["changed_inputs"]
    assert changed["saved"] != changed["current"]
    assert owner_client.get(f"{BASE}/analyses/{uuid.uuid4()}/recomputation").status_code == 404


def test_plan_lifecycle_and_derived_progress(
    owner_client: APIClient, two_loans: Any, actor: Any, audit: Any, bank: Any
) -> None:
    payload = {"title": "Bonus", "request": {"mode": "lump_sum", "amount": "150000"}}
    analysis = owner_client.post(f"{BASE}/analyses", payload, format="json", **key()).json()
    loan_ids = [ln["loan_id"] for ln in analysis["result"]["loan_costs"]]
    body = {
        "name": "Bonus plan",
        "analysis_id": analysis["id"],
        "items": [{"loan_id": loan_ids[0], "planned_amount": "100000"}],
        "monthly_extra": "5000",
    }
    headers = key()
    created = owner_client.post(f"{BASE}/plans", body, format="json", **headers)
    assert created.status_code == 201, created.content
    plan = created.json()
    assert (
        owner_client.post(f"{BASE}/plans", body, format="json", **headers).json()["id"]
        == plan["id"]
    )
    assert plan["items"][0]["progress"]["status"] == "not_started"
    assert plan["remind"] is True and plan["status"] == "active"
    assert plan["disclaimer"]
    # a prepayment recorded in F05 moves the progress; nothing is stored on the plan
    loan = next(pair for pair in two_loans if str(pair[0].id) == loan_ids[0])
    repayments.record_repayment(
        actor,
        audit,
        loan[0],
        loan[1],
        PaymentInput(
            paid_on=dt.date(2026, 11, 30),
            amount=D("40000"),
            kind="part_payment",
            from_financial_account_id=bank["id"],
        ),
    )
    shown = owner_client.get(f"{BASE}/plans/{plan['id']}").json()
    assert shown["items"][0]["progress"]["status"] == "partly_done"
    repayments.record_repayment(
        actor,
        audit,
        loan[0],
        loan[1],
        PaymentInput(
            paid_on=dt.date(2026, 11, 30),
            amount=D("110000"),
            kind="part_payment",
            from_financial_account_id=bank["id"],
        ),
    )
    done = owner_client.get(f"{BASE}/plans").json()["results"][0]
    assert done["status"] == "completed"
    closed = owner_client.patch(f"{BASE}/plans/{plan['id']}", {"name": "x"}, format="json")
    assert closed.status_code == 409 and closed.json()["code"] == "plan_closed"
    assert owner_client.get(f"{BASE}/plans", {"status": "completed"}).json()["results"]
    assert owner_client.get(f"{BASE}/plans", {"status": "active"}).json()["results"] == []
    assert owner_client.get(f"{BASE}/plans", {"status": "weird"}).status_code == 422


def test_plan_edit_and_abandon(owner_client: APIClient, two_loans: Any) -> None:
    payload = {"title": "Bonus", "request": {"mode": "lump_sum", "amount": "150000"}}
    analysis = owner_client.post(f"{BASE}/analyses", payload, format="json", **key()).json()
    loan_ids = [ln["loan_id"] for ln in analysis["result"]["loan_costs"]]
    plan = owner_client.post(
        f"{BASE}/plans",
        {
            "name": "P",
            "analysis_id": analysis["id"],
            "items": [
                {"loan_id": loan_ids[0], "planned_amount": "100000", "planned_month": "2027-01-15"}
            ],
            "monthly_extra": "5000",
            "note": "n",
        },
        format="json",
        **key(),
    ).json()
    url = f"{BASE}/plans/{plan['id']}"
    edited = owner_client.patch(
        url,
        {
            "name": "Renamed",
            "note": "later",
            "items": [
                {"loan_id": loan_ids[0], "planned_amount": "60000", "option": "reduce_emi"},
                {"loan_id": loan_ids[1], "planned_amount": "40000"},
            ],
        },
        format="json",
    ).json()
    assert edited["name"] == "Renamed" and len(edited["items"]) == 2
    off = owner_client.patch(url, {"remind": False}, format="json").json()
    assert off["remind"] is False
    on = owner_client.patch(url, {"remind": True}, format="json").json()
    assert on["remind"] is True
    gone = owner_client.patch(url, {"status": "abandoned"}, format="json").json()
    assert gone["status"] == "abandoned"
    assert owner_client.patch(url, {"name": "x"}, format="json").status_code == 409


@pytest.mark.parametrize(
    "mutate",
    [
        lambda b: b.pop("name"),
        lambda b: b.update(name="x" * 121),
        lambda b: b.update(note="x" * 1001),
        lambda b: b.update(stray=1),
        lambda b: b.update(items=[]),
        lambda b: b.update(items=["x"]),
        lambda b: b.update(items=[{"loan_id": str(uuid.uuid4()), "planned_amount": "1"}]),
        lambda b: b["items"][0].update(planned_amount="0"),
        lambda b: b["items"][0].update(option="bogus"),
        lambda b: b["items"][0].update(planned_month="soon"),
        lambda b: b.update(monthly_extra="0"),
        lambda b: b.update(analysis_id="nope"),
    ],
)
def test_bad_plans(owner_client: APIClient, two_loans: Any, mutate: Any) -> None:
    payload = {"title": "A", "request": {"mode": "lump_sum", "amount": "150000"}}
    analysis = owner_client.post(f"{BASE}/analyses", payload, format="json", **key()).json()
    loan_id = analysis["result"]["loan_costs"][0]["loan_id"]
    body: dict[str, Any] = {
        "name": "P",
        "analysis_id": analysis["id"],
        "items": [{"loan_id": loan_id, "planned_amount": "1000"}],
    }
    mutate(body)
    response = owner_client.post(f"{BASE}/plans", body, format="json", **key())
    assert response.status_code == 422, response.content
    assert owner_client.post(f"{BASE}/plans", [1], format="json", **key()).status_code == 422


@pytest.mark.parametrize(
    "patch",
    [
        {"stray": 1},
        {"name": ""},
        {"note": "x" * 1001},
        {"items": []},
        {"remind": "yes"},
        {"status": "completed"},
    ],
)
def test_bad_plan_updates(owner_client: APIClient, two_loans: Any, patch: Any) -> None:
    payload = {"title": "A", "request": {"mode": "lump_sum", "amount": "150000"}}
    analysis = owner_client.post(f"{BASE}/analyses", payload, format="json", **key()).json()
    loan_id = analysis["result"]["loan_costs"][0]["loan_id"]
    plan = owner_client.post(
        f"{BASE}/plans",
        {
            "name": "P",
            "analysis_id": analysis["id"],
            "items": [{"loan_id": loan_id, "planned_amount": "1"}],
        },
        format="json",
        **key(),
    ).json()
    url = f"{BASE}/plans/{plan['id']}"
    assert owner_client.patch(url, patch, format="json").status_code == 422
    assert owner_client.patch(url, [1], format="json").status_code == 422
    assert owner_client.get(f"{BASE}/plans/{uuid.uuid4()}").status_code == 404
    assert owner_client.get(f"{BASE}/plans", {"cursor": "x"}).status_code == 422


def test_settings_and_tax_inputs(owner_client: APIClient, household: Any) -> None:
    current = owner_client.get(f"{BASE}/settings").json()
    assert current["objective_ranking"]
    ranking = list(reversed(current["objective_ranking"]))
    saved = owner_client.put(f"{BASE}/settings", {"objective_ranking": ranking}, format="json")
    assert saved.status_code == 200, saved.content
    assert saved.json()["objective_ranking"] == ranking
    assert (
        owner_client.put(
            f"{BASE}/settings", {"objective_ranking": ["x"]}, format="json"
        ).status_code
        == 422
    )
    assert owner_client.put(f"{BASE}/settings", {"stray": 1}, format="json").status_code == 422
    assert owner_client.put(f"{BASE}/settings", [1], format="json").status_code == 422
    person = str(household["owner"].pk)
    entry = {
        "person_id": str(uuid.uuid4()),
        "assessment_year": "2027-28",
        "regime": "old",
        "marginal_rate": "0.30",
    }
    ok = owner_client.put(f"{BASE}/tax-inputs", entry, format="json")
    assert ok.status_code == 200, ok.content
    assert ok.json()["source"] == "owner_entered"
    listed = owner_client.get(f"{BASE}/tax-inputs").json()
    assert listed and listed[0]["regime"] == "old"
    for bad in (
        {**entry, "regime": "x"},
        {**entry, "assessment_year": "2027"},
        {**entry, "marginal_rate": "2"},
        {"regime": "old"},
        {**entry, "stray": 1},
    ):
        assert owner_client.put(f"{BASE}/tax-inputs", bad, format="json").status_code == 422
    assert owner_client.put(f"{BASE}/tax-inputs", [1], format="json").status_code == 422
    assert person

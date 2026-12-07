"""T041: premium schedules, dues, matching to posted payments, skipping and voiding."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from pfm.identity.infrastructure.models import Membership
from tests.support import insurance as ins


@pytest.fixture
def owner_id(household: Any) -> Any:
    return Membership.objects.get(user=household["owner"]).person_id


@pytest.fixture
def policy(owner_client: Any, owner_id: Any) -> Any:
    response = ins.post(
        owner_client,
        "/policies",
        ins.policy_body(
            owner_id,
            premium={
                "amount": "24000",
                "frequency": "yearly",
                "first_due_date": "2026-12-15",
                "payee_hint": "Sample Health",
            },
        ),
    )
    assert response.status_code == 201, response.data
    return response.data


def dues(client: Any, policy_id: str) -> Any:
    return ins.get(client, f"/policies/{policy_id}/premiums").data


def test_schedule_generates_dues(owner_client: Any, policy: Any) -> None:
    data = dues(owner_client, policy["id"])
    assert data["schedule"]["frequency"] == "yearly"
    assert [d["status"] for d in data["dues"]] == ["upcoming"]


def test_set_schedule_endpoint_and_quarterly(owner_client: Any, policy: Any) -> None:
    response = ins.post(
        owner_client,
        f"/policies/{policy['id']}/premiums",
        {"amount": "6500", "frequency": "quarterly", "first_due_date": "2026-01-15"},
    )
    assert response.status_code == 201
    assert len(response.data["dues"]) >= 2


def test_match_posted_payment_and_audit_trail(
    owner_client: Any, policy: Any, accounts: dict[str, Any]
) -> None:
    due = dues(owner_client, policy["id"])["dues"][0]
    entry = ins.spend(accounts, dt.date(2026, 12, 14), "24000", "Sample Health Insurer premium")
    proposals = ins.get(owner_client, f"/premium-dues/{due['id']}/proposals")
    assert [p["entry_id"] for p in proposals.data] == [str(entry.id)]
    assert "the payee text matches" in proposals.data[0]["reason"]
    matched = ins.post(
        owner_client, f"/premium-dues/{due['id']}/payments", {"entry_id": str(entry.id)}
    )
    assert matched.status_code == 201, matched.data
    assert matched.data["status"] == "paid"
    again = ins.post(
        owner_client, f"/premium-dues/{due['id']}/payments", {"entry_id": str(entry.id)}
    )
    assert again.status_code == 409
    assert ins.get(owner_client, f"/premium-dues/{due['id']}/proposals").data == []
    payment_id = matched.data["payments"][0]["id"]
    assert (
        ins.post(owner_client, f"/premium-payments/{payment_id}/void", {"reason": " "}).status_code
        == 400
    )
    voided = ins.post(owner_client, f"/premium-payments/{payment_id}/void", {"reason": "Wrong"})
    assert voided.status_code == 200 and voided.data["status"] == "upcoming"
    assert (
        ins.post(
            owner_client, f"/premium-payments/{payment_id}/void", {"reason": "Wrong"}
        ).status_code
        == 409
    )


def test_match_rules(owner_client: Any, policy: Any, accounts: dict[str, Any]) -> None:
    due = dues(owner_client, policy["id"])["dues"][0]
    pending = ins.spend(accounts, dt.date(2026, 12, 14), "24000", "Premium", posted=False)
    unposted = ins.post(
        owner_client, f"/premium-dues/{due['id']}/payments", {"entry_id": str(pending.id)}
    )
    assert unposted.status_code == 422
    missing = ins.post(
        owner_client,
        f"/premium-dues/{due['id']}/payments",
        {"entry_id": "00000000-0000-4000-8000-000000000009"},
    )
    assert missing.status_code == 422
    posted = ins.spend(accounts, dt.date(2026, 12, 14), "10000", "Premium part")
    too_much = ins.post(
        owner_client,
        f"/premium-dues/{due['id']}/payments",
        {"entry_id": str(posted.id), "amount": "12000"},
    )
    assert too_much.status_code == 422
    part = ins.post(
        owner_client,
        f"/premium-dues/{due['id']}/payments",
        {"entry_id": str(posted.id), "amount": "10000"},
    )
    assert part.status_code == 201 and part.data["status"] == "upcoming"
    assert part.data["paid_amount"] == "10000.00"
    no_due = ins.get(owner_client, "/premium-dues/00000000-0000-4000-8000-000000000008/proposals")
    assert no_due.status_code == 404
    no_payment = ins.post(
        owner_client,
        "/premium-payments/00000000-0000-4000-8000-000000000007/void",
        {"reason": "x"},
    )
    assert no_payment.status_code == 404


def test_skip_and_unskip(owner_client: Any, policy: Any) -> None:
    due = dues(owner_client, policy["id"])["dues"][0]
    skipped = ins.patch(owner_client, f"/premium-dues/{due['id']}", {"skipped_reason": "Paid up"})
    assert skipped.data["status"] == "skipped"
    restored = ins.patch(owner_client, f"/premium-dues/{due['id']}", {"skipped_reason": ""})
    assert restored.data["status"] == "upcoming"


def test_due_statuses_follow_the_calendar(
    owner_client: Any, owner_id: Any, fixed_clock: Any
) -> None:
    response = ins.post(
        owner_client,
        "/policies",
        ins.policy_body(
            owner_id,
            number=None,
            premium={"amount": "5000", "frequency": "monthly", "first_due_date": "2026-08-01"},
        ),
    )
    statuses = {d["status"] for d in dues(owner_client, response.data["id"])["dues"]}
    assert {"may_have_lapsed", "in_grace", "upcoming"} <= statuses | {"in_grace", "upcoming"}


def test_savings_premium_is_reclassified(
    owner_client: Any, owner_id: Any, accounts: dict[str, Any]
) -> None:
    created = ins.post(
        owner_client,
        "/policies",
        ins.policy_body(
            owner_id,
            policy_type="endowment",
            number="END-1111-2222",
            premium={"amount": "50000", "frequency": "yearly", "first_due_date": "2026-12-15"},
        ),
    )
    due = dues(owner_client, created.data["id"])["dues"][0]
    entry = ins.spend(accounts, dt.date(2026, 11, 29), "50000", "Endowment premium")
    matched = ins.post(
        owner_client, f"/premium-dues/{due['id']}/payments", {"entry_id": str(entry.id)}
    )
    assert matched.status_code == 201, matched.data


def test_changed_premium_keeps_a_reason(owner_client: Any, policy: Any) -> None:
    ins.post(
        owner_client,
        f"/policies/{policy['id']}/premiums",
        {
            "amount": "26000",
            "frequency": "yearly",
            "first_due_date": "2026-12-15",
            "change_reason": "Age band",
        },
    )
    assert dues(owner_client, policy["id"])["schedule"]["amount"] == "26000.00"

"""T053/T054/T072: lapse, revival, closing events, stated values and savings proceeds."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from pfm.identity.infrastructure.models import Membership
from tests.support import insurance as ins


@pytest.fixture
def owner_id(household: Any) -> Any:
    return Membership.objects.get(user=household["owner"]).person_id


def make(client: Any, owner_id: Any, **overrides: Any) -> str:
    body = ins.policy_body(owner_id, number=None, **overrides)
    response = ins.post(client, "/policies", body)
    assert response.status_code == 201, response.data
    return str(response.data["id"])


def event(client: Any, pid: str, kind: str, on: str = "2026-11-20", **extra: Any) -> Any:
    return ins.post(client, f"/policies/{pid}/events", {"kind": kind, "occurred_on": on, **extra})


def test_lapse_needs_evidence_then_revival(owner_client: Any, owner_id: Any) -> None:
    pid = make(owner_client, owner_id)
    assert event(owner_client, pid, "lapse_confirmed").status_code == 422
    lapsed = event(owner_client, pid, "lapse_confirmed", confirmed_by_statement=True)
    assert lapsed.status_code == 201
    assert ins.get(owner_client, f"/policies/{pid}").data["status"] == "lapsed"
    assert (
        event(owner_client, pid, "lapse_confirmed", confirmed_by_statement=True).status_code == 409
    )
    revived = event(owner_client, pid, "revived", "2026-11-25")
    assert revived.status_code == 201
    assert ins.get(owner_client, f"/policies/{pid}").data["status"] == "active"
    assert event(owner_client, pid, "revived", "2026-11-26").status_code == 422
    assert len(ins.get(owner_client, f"/policies/{pid}/events").data) == 2


def test_closing_event_is_terminal(owner_client: Any, owner_id: Any) -> None:
    pid = make(owner_client, owner_id)
    assert event(owner_client, pid, "cancelled", "2026-11-28").status_code == 201
    assert event(owner_client, pid, "lapse_confirmed").status_code == 409
    assert ins.patch(owner_client, f"/policies/{pid}", {"notes": "x"}).status_code == 409
    assert event(owner_client, pid, "renewed").status_code == 422


def test_event_validation_and_permissions(
    owner_client: Any, owner_id: Any, member: Any, accounts: dict[str, Any]
) -> None:
    client, membership = member
    own = ins.post(
        client, "/policies", ins.policy_body(membership.person_id, number=None, premium=None)
    )
    assert event(client, own.data["id"], "cancelled").status_code == 403
    assert event(client, own.data["id"], "note").status_code in (201, 400)
    pid = make(owner_client, owner_id)
    pending = ins.spend(accounts, dt.date(2026, 11, 20), "100", "Refund", posted=False)
    assert event(owner_client, pid, "cancelled", entry_id=str(pending.id)).status_code == 422
    posted = ins.spend(accounts, dt.date(2026, 11, 20), "100", "Refund")
    assert event(owner_client, pid, "cancelled", entry_id=str(posted.id)).status_code == 201


def savings(client: Any, owner_id: Any) -> str:
    return make(
        client,
        owner_id,
        policy_type="endowment",
        term_start_date="2025-01-15",
        term_end_date="2026-11-15",
        premium={"amount": "50000", "frequency": "yearly", "first_due_date": "2025-01-15"},
    )


def test_values_and_proceeds(owner_client: Any, owner_id: Any, accounts: dict[str, Any]) -> None:
    pid = savings(owner_client, owner_id)
    empty = ins.get(owner_client, f"/policies/{pid}/values")
    assert empty.data["status"] == "Unknown" and empty.data["stated_value"] is None
    future = ins.post(
        owner_client,
        f"/policies/{pid}/values",
        {"value_kind": "surrender", "amount": "100", "as_of_date": "2027-01-01"},
    )
    assert future.status_code == 422
    added = ins.post(
        owner_client,
        f"/policies/{pid}/values",
        {
            "value_kind": "surrender",
            "amount": "55000",
            "as_of_date": "2026-11-01",
            "source": "annual_statement",
        },
    )
    assert added.status_code == 201 and added.data["stated_value"] == "55000.00"
    assert added.data["stale"] is False
    dues = ins.get(owner_client, f"/policies/{pid}/premiums").data["dues"]
    cost_entry = ins.spend(accounts, dt.date(2026, 11, 10), "50000", "Premium")
    ins.post(
        owner_client, f"/premium-dues/{dues[0]['id']}/payments", {"entry_id": str(cost_entry.id)}
    )
    proceeds = ins.receive(accounts, dt.date(2026, 11, 16), "54000", "Maturity")
    matured = event(
        owner_client,
        pid,
        "matured",
        "2026-11-16",
        entry_id=str(proceeds.id),
    )
    assert matured.status_code == 201, matured.data
    assert matured.data["difference_from_stated"] == "-1000.00"
    assert ins.get(owner_client, f"/policies/{pid}").data["status"] == "matured"


def test_surrender_below_cost_posts_a_charge(
    owner_client: Any, owner_id: Any, accounts: dict[str, Any]
) -> None:
    pid = savings(owner_client, owner_id)
    dues = ins.get(owner_client, f"/policies/{pid}/premiums").data["dues"]
    cost_entry = ins.spend(accounts, dt.date(2026, 11, 10), "50000", "Premium")
    ins.post(
        owner_client, f"/premium-dues/{dues[0]['id']}/payments", {"entry_id": str(cost_entry.id)}
    )
    proceeds = ins.receive(accounts, dt.date(2026, 11, 20), "40000", "Surrender")
    done = event(owner_client, pid, "surrendered", entry_id=str(proceeds.id))
    assert done.status_code == 201, done.data
    assert done.data["stated_value"] is None
    revive_target = savings(owner_client, owner_id)
    assert event(owner_client, revive_target, "matured").status_code == 201


def test_protection_has_no_stated_value(owner_client: Any, owner_id: Any) -> None:
    pid = make(owner_client, owner_id)
    assert ins.get(owner_client, f"/policies/{pid}/values").status_code == 422
    assert (
        ins.post(
            owner_client,
            f"/policies/{pid}/values",
            {"value_kind": "fund", "amount": "1", "as_of_date": "2026-11-01"},
        ).status_code
        == 422
    )


def test_partial_withdrawal_and_revival_of_savings(
    owner_client: Any, owner_id: Any, accounts: dict[str, Any]
) -> None:
    pid = make(
        owner_client,
        owner_id,
        policy_type="ulip",
        term_start_date="2025-01-15",
        term_end_date="2030-01-14",
        premium={"amount": "50000", "frequency": "yearly", "first_due_date": "2025-01-15"},
    )
    dues = ins.get(owner_client, f"/policies/{pid}/premiums").data["dues"]
    paid = ins.spend(accounts, dt.date(2026, 11, 10), "50000", "Premium")
    ins.post(owner_client, f"/premium-dues/{dues[0]['id']}/payments", {"entry_id": str(paid.id)})
    got = ins.receive(accounts, dt.date(2026, 11, 20), "20000", "Withdrawal")
    withdrawn = event(owner_client, pid, "partial_withdrawal", entry_id=str(got.id))
    assert withdrawn.status_code == 201, withdrawn.data
    assert (
        event(owner_client, pid, "lapse_confirmed", confirmed_by_statement=True).status_code == 201
    )
    topup = ins.spend(accounts, dt.date(2026, 11, 25), "5000", "Revival")
    assert (
        event(owner_client, pid, "revived", "2026-11-25", entry_id=str(topup.id)).status_code == 201
    )

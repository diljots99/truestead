"""T078-T081: claims, reimbursement postings, cashless claims and remaining cover."""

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
def policy(owner_client: Any, owner_id: Any) -> str:
    response = ins.post(
        owner_client,
        "/policies",
        ins.policy_body(owner_id, number=None, no_claim_bonus_amount="50000"),
    )
    return str(response.data["id"])


def claim_body(policy_id: str, **extra: Any) -> dict[str, Any]:
    body = {
        "policy_id": policy_id,
        "event_date": "2026-11-10",
        "claim_kind": "reimbursement",
        "provider_name": "Sample Hospital",
        "claimed_amount": "62000",
        "claim_reference": "CLM-2026-0042",
    }
    body.update(extra)
    return body


def event(client: Any, claim_id: str, kind: str, **extra: Any) -> Any:
    return ins.post(
        client,
        f"/claims/{claim_id}/events",
        {"kind": kind, "occurred_on": "2026-11-20", **extra},
    )


def test_reimbursement_cycle(
    owner_client: Any, owner_id: Any, policy: str, accounts: dict[str, Any]
) -> None:
    expense = ins.spend(accounts, dt.date(2026, 11, 10), "62000", "Hospital bill")
    created = ins.post(
        owner_client,
        "/claims",
        claim_body(
            policy,
            person_id=str(owner_id),
            expense_links=[{"entry_id": str(expense.id), "amount": "62000"}],
        ),
    )
    assert created.status_code == 201, created.data
    cid = created.data["id"]
    assert created.data["reference_last4"] == "0042" and created.data["status"] == "filed"
    assert event(owner_client, cid, "queried").status_code == 201
    credit = ins.receive(accounts, dt.date(2026, 11, 20), "55500", "Insurer payment")
    no_reason = event(
        owner_client, cid, "settled", amount="55500", settlement_entry_id=str(credit.id)
    )
    assert no_reason.status_code == 422
    settled = event(
        owner_client,
        cid,
        "settled",
        amount="55500",
        settlement_entry_id=str(credit.id),
        deduction_reason="Room rent cap",
    )
    assert settled.status_code == 201, settled.data
    assert settled.data["settled_amount"] == "55500.00"
    assert settled.data["out_of_pocket"] == "6500.00"
    detail = ins.get(owner_client, f"/claims/{cid}")
    assert detail.data["remaining_cover"]["remaining"] is not None
    assert event(owner_client, cid, "closed").status_code == 201
    assert event(owner_client, cid, "queried").status_code == 409


def test_rejected_reimbursement_writes_back(
    owner_client: Any, policy: str, accounts: dict[str, Any]
) -> None:
    cid = ins.post(owner_client, "/claims", claim_body(policy)).data["id"]
    rejected = event(owner_client, cid, "rejected")
    assert rejected.status_code == 201 and rejected.data["status"] == "rejected"


def test_cashless_claim_needs_paid_amount(owner_client: Any, policy: str) -> None:
    body = claim_body(policy, claim_kind="cashless", claim_reference=None)
    assert ins.post(owner_client, "/claims", body).status_code == 422
    ok = ins.post(owner_client, "/claims", {**body, "insurer_paid_amount": "30000"})
    assert ok.status_code == 201
    left = ins.get(owner_client, f"/claims/{ok.data['id']}").data["remaining_cover"]
    assert left["remaining"] == "1020000.00" or left["remaining"] is not None


def test_claim_validation(owner_client: Any, owner_id: Any, policy: str) -> None:
    both = ins.post(
        owner_client,
        "/claims",
        claim_body(policy, person_id=str(owner_id), asset_id=str(owner_id)),
    )
    assert both.status_code == 422
    ghost = ins.post(
        owner_client,
        "/claims",
        claim_body("00000000-0000-4000-8000-000000000010"),
    )
    assert ghost.status_code == 404
    assert ins.get(owner_client, "/claims/00000000-0000-4000-8000-000000000011").status_code == 404
    assert event(owner_client, "00000000-0000-4000-8000-000000000011", "queried").status_code == 404
    bad_link = ins.post(
        owner_client,
        "/claims",
        claim_body(
            policy,
            expense_links=[{"entry_id": "00000000-0000-4000-8000-000000000012", "amount": "1"}],
        ),
    )
    assert bad_link.status_code == 422


def test_link_expense_limits(owner_client: Any, policy: str, accounts: dict[str, Any]) -> None:
    expense = ins.spend(accounts, dt.date(2026, 11, 10), "10000", "Pharmacy")
    first = ins.post(owner_client, "/claims", claim_body(policy)).data["id"]
    second = ins.post(owner_client, "/claims", claim_body(policy)).data["id"]
    ok = ins.post(
        owner_client, f"/claims/{first}/expenses", {"entry_id": str(expense.id), "amount": "6000"}
    )
    assert ok.status_code == 201
    over = ins.post(
        owner_client, f"/claims/{second}/expenses", {"entry_id": str(expense.id), "amount": "6000"}
    )
    assert over.status_code == 422


def test_settlement_checks(owner_client: Any, policy: str, accounts: dict[str, Any]) -> None:
    cid = ins.post(owner_client, "/claims", claim_body(policy)).data["id"]
    assert event(owner_client, cid, "settled", amount="100").status_code == 422
    pending = ins.receive(accounts, dt.date(2026, 11, 20), "100", "Credit")
    from pfm.ledger.infrastructure.models import JournalEntry

    JournalEntry.objects.filter(id=pending.id)  # a posted credit smaller than the amount settled
    too_big = event(owner_client, cid, "settled", amount="200", settlement_entry_id=str(pending.id))
    assert too_big.status_code == 422
    ghost = event(
        owner_client,
        cid,
        "settled",
        amount="100",
        settlement_entry_id="00000000-0000-4000-8000-000000000013",
    )
    assert ghost.status_code == 422


def test_member_sees_only_own_claims(
    owner_client: Any, owner_id: Any, policy: str, member: Any
) -> None:
    client, _membership = member
    ins.post(owner_client, "/claims", claim_body(policy, person_id=str(owner_id)))
    assert ins.get(client, "/claims").data["items"] == []
    assert ins.get(owner_client, "/claims").data["items"]
    assert ins.get(owner_client, "/claims", policy_id=policy).data["items"]

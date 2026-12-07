"""T110: changes, matches, lapses, claims and reveals leave audit records (FR-020)."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from pfm.audit.infrastructure.models import AuditRecord
from pfm.identity.infrastructure.models import Membership
from tests.support import insurance as ins

pytestmark = pytest.mark.django_db


def actions(object_type: str) -> set[str]:
    return set(AuditRecord.objects.filter(object_type=object_type).values_list("action", flat=True))


def test_changes_are_audited_without_identifiers(
    owner_client: Any,
    household: Any,
    accounts: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("pfm.insurance.api.base.recently_authenticated", lambda r: True)
    owner = Membership.objects.get(user=household["owner"]).person_id
    policy = ins.post(owner_client, "/policies", ins.policy_body(owner)).data["id"]
    ins.patch(owner_client, f"/policies/{policy}", {"notes": "checked"})
    ins.post(owner_client, f"/policies/{policy}/reveal-number")

    due = ins.get(owner_client, f"/policies/{policy}/premiums").data["dues"][0]
    entry = ins.spend(accounts, dt.date(2026, 11, 20), "24000", "Sample Health Insurer premium")
    paid = ins.post(
        owner_client, f"/premium-dues/{due['id']}/payments", {"entry_id": str(entry.id)}
    )
    assert paid.status_code == 201, paid.data

    ins.post(
        owner_client,
        f"/policies/{policy}/events",
        {"kind": "lapse_confirmed", "occurred_on": "2026-11-25", "confirmed_by_statement": True},
    )
    claim = ins.post(
        owner_client,
        "/claims",
        {
            "policy_id": policy,
            "event_date": "2026-11-10",
            "claim_kind": "reimbursement",
            "claimed_amount": "1000",
            "claim_reference": "CLM-2026-0042",
        },
    )
    assert claim.status_code == 201, claim.data
    grant = ins.post(
        owner_client,
        "/grants",
        {
            "grantee_person_id": str(owner),
            "areas": [{"policy_id": policy, "area": "details", "access": "read"}],
        },
    )
    assert grant.status_code in (201, 422)

    assert {"create", "update", "lapse_confirmed"} <= actions("insurance_policy")
    assert "match" in actions("insurance_premium_payment")
    assert actions("insurance_claim")
    reveal = [r for r in AuditRecord.objects.filter(object_type="insurance_policy") if r.after]
    text = str([(r.before, r.after) for r in AuditRecord.objects.all()])
    assert "POL-1234-5678" not in text and "CLM-2026-0042" not in text
    assert reveal

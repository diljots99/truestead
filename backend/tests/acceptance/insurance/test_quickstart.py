"""T098: the quickstart's headline scenarios end to end (SC-001, SC-002, SC-007, SC-008)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import IntegrityError, transaction
from rest_framework.test import APIClient

from pfm.audit.infrastructure.models import AuditRecord
from pfm.common import tenancy
from pfm.identity.infrastructure.models import Membership
from pfm.insurance.infrastructure.models import PremiumDue, PremiumPayment
from tests.support import insurance as ins

pytestmark = pytest.mark.django_db


def test_record_match_report_and_isolate(
    owner_client: Any,
    household: Any,
    accounts: dict[str, Any],
    other_household: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("pfm.insurance.api.base.recently_authenticated", lambda r: True)
    owner = Membership.objects.get(user=household["owner"]).person_id

    # Scenario 1: a policy is recorded; the number is masked and a reveal is audited.
    policy = ins.post(owner_client, "/policies", ins.policy_body(owner))
    assert policy.status_code == 201
    pid = policy.data["id"]
    assert policy.data["number_last4"] == "5678" and "POL-1234" not in str(policy.data)
    revealed = ins.post(owner_client, f"/policies/{pid}/reveal-number")
    assert revealed.data["number"] == "POL12345678"
    assert AuditRecord.objects.filter(object_type="insurance_policy", action="insurance_identifier.revealed")

    # Scenario 2: a posted payment is proposed, matched, and the due shows paid (SC-001).
    due = ins.get(owner_client, f"/policies/{pid}/premiums").data["dues"][0]
    entry = ins.spend(accounts, dt.date(2026, 12, 14), "24000", "Sample Health Insurer premium")
    assert ins.get(owner_client, f"/premium-dues/{due['id']}/proposals").data
    matched = ins.post(
        owner_client, f"/premium-dues/{due['id']}/payments", {"entry_id": str(entry.id)}
    )
    assert matched.data["status"] == "paid"

    # SC-002: a payment with no ledger entry is refused by the database.
    other_due = PremiumDue.objects.get(id=due["id"])
    with pytest.raises(IntegrityError), transaction.atomic():
        PremiumPayment.objects.create(
            tenant_id=other_due.tenant_id,
            due=other_due,
            amount=Decimal("1"),
            payer_person_id=owner,
        )

    # Scenario 7: the tax feed equals the matched payments for the year.
    feed = ins.get(owner_client, "/tax/premiums", financial_year=2026)
    assert Decimal(feed.data["total"]) == Decimal("24000")

    # Scenario 8: another household sees nothing (SC-007).
    stranger = APIClient()
    stranger.force_authenticate(other_household["owner"])
    tenancy.activate_tenant(other_household["tenant"].id)
    assert ins.get(stranger, f"/policies/{pid}").status_code == 404
    assert ins.get(stranger, "/policies").data["items"] == []

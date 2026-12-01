"""T067: the matching settings are the owner's to change, are validated and are audited."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.accounts.application import settings as account_settings
from pfm.audit.infrastructure.models import AuditRecord
from tests.integration.accounts.conftest import inr

pytestmark = pytest.mark.django_db


def put(client: APIClient, **changes: Any) -> Any:
    body = {
        "transfer_window_days": 5,
        "fee_tolerance_amount": inr("250.00"),
        "fee_tolerance_pct": "0.50",
        "fx_tolerance_pct": "2",
        **changes,
    }
    return client.put("/api/v1/settings/accounts", body, format="json")


def test_the_owner_changes_the_settings_and_matching_uses_them(
    owner_client: APIClient, household: Any
) -> None:
    saved = put(owner_client)
    assert saved.status_code == 200, saved.json()
    assert saved.json()["transfer_window_days"] == 5
    assert saved.json()["fx_tolerance_pct"] == "2.00"
    matching = account_settings.match_settings()
    assert (
        matching.window_days,
        str(matching.fee_tolerance_amount),
        str(matching.fee_tolerance_pct),
    ) == (
        5,
        "250.0000",
        "0.50",
    )
    assert owner_client.get("/api/v1/settings/accounts").json()["transfer_window_days"] == 5
    assert AuditRecord.objects.filter(action="update", object_type="account_settings").count() == 1


def test_members_can_read_but_not_change_and_bad_values_are_refused(
    owner_client: APIClient, member: tuple[APIClient, Any], household: Any
) -> None:
    client, _ = member
    assert client.get("/api/v1/settings/accounts").status_code == 200
    assert put(client).status_code == 403
    assert put(owner_client, transfer_window_days=11).status_code == 400
    assert put(owner_client, transfer_window_days=-1).status_code == 400
    assert put(owner_client, fee_tolerance_pct="101").status_code == 422
    assert put(owner_client, fee_tolerance_pct="-1").status_code == 422
    assert put(owner_client, fx_tolerance_pct=5).status_code == 400  # a number, not text
    assert put(owner_client, fx_tolerance_pct="abc").status_code == 400
    assert put(owner_client, fee_tolerance_amount=inr("-5.00")).status_code == 422
    assert (
        put(owner_client, fee_tolerance_amount={"amount": "5.00", "currency": "USD"}).status_code
        == 422
    )
    assert put(owner_client, surprise=1).status_code == 400

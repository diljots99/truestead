"""T113: the insurance data export is complete for the household and never carries identifiers."""

from __future__ import annotations

from typing import Any

import pytest

from pfm.identity.infrastructure.models import Membership
from pfm.insurance.application import export
from tests.support import insurance as ins

pytestmark = pytest.mark.django_db


def test_export_lists_rows_and_masks_identifiers(owner_client: Any, household: Any) -> None:
    owner = Membership.objects.get(user=household["owner"]).person_id
    created = ins.post(owner_client, "/policies", ins.policy_body(owner))
    assert created.status_code == 201
    data = export.export_data()
    rows = data["insurance_policy"]
    assert [r["id"] for r in rows] == [created.data["id"]]
    assert rows[0]["number_last4"] == "5678"
    assert "POL-1234-5678" not in str(data)
    assert not any("ciphertext" in key or key.endswith("_index") for r in rows for key in r)
    assert data["insurance_policy_insured"]

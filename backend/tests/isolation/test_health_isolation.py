"""SC-007, T019, T024, T045: every health endpoint refuses cross-tenant and cross-member access."""

# ruff: noqa: F811

from __future__ import annotations

import uuid
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.health.infrastructure import models as m
from tests.support.health import api, facts  # noqa: F401

pytestmark = pytest.mark.django_db
BASE = "/api/v1/health-score"
READS = [
    "",
    "/summary",
    "/components/savings",
    "/history",
    "/history/2026-10-31",
    "/history/2026-10-31/explanation",
    "/settings",
    "/settings/versions",
]


def test_unauthenticated_requests_are_refused(db: None) -> None:
    client = APIClient()
    for path in READS:
        assert client.get(BASE + path).status_code in (401, 403), path
    assert client.put(f"{BASE}/settings", {}, format="json").status_code in (401, 403)
    assert client.post(f"{BASE}/settings/reset").status_code in (401, 403)


def test_another_household_sees_nothing_of_ours(
    owner_client: Any,
    household: Any,
    other_household: Any,
    facts: Any,
) -> None:
    from pfm.common import tenancy

    facts("twelve-months")
    assert owner_client.get(f"{BASE}/history").status_code == 200
    ours = m.Snapshot.objects.count()
    assert ours == 12
    other = APIClient()
    other.force_authenticate(other_household["owner"])
    tenancy.activate_tenant(other_household["tenant"].id)
    assert m.Snapshot.objects.count() == 0 and m.SettingsVersion.objects.count() == 0
    assert other.get(f"{BASE}/settings").json()["version_no"] == 1
    other_history = other.get(f"{BASE}/history").json()  # computed from the other household's facts
    assert len(other_history["items"]) == 12
    tenancy.activate_tenant(other_household["tenant"].id)
    assert m.Snapshot.objects.count() == 12
    tenancy.activate_tenant(household["tenant"].id)


def test_a_member_cannot_reach_household_or_another_members_scope(member: Any, facts: Any) -> None:
    client, _ = member
    facts()
    for path in ("", "/summary", "/components/debt", "/history"):
        assert client.get(BASE + path, {"scope": "household"}).status_code == 403, path
        stranger = {"scope": "member", "member_id": str(uuid.uuid4())}
        assert client.get(BASE + path, stranger).status_code == 403, path
    assert client.get(f"{BASE}/history/2026-10-31", {"scope": "household"}).status_code == 403
    explain = client.get(f"{BASE}/history/2026-10-31/explanation", {"scope": "household"})
    assert explain.status_code == 403


def test_the_owner_cannot_ask_for_someone_outside_the_household(
    owner_client: Any, facts: Any
) -> None:
    facts()
    r = owner_client.get(BASE, {"scope": "member", "member_id": str(uuid.uuid4())})
    assert r.status_code == 422

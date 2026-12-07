"""SC-007: another household never reaches property data, and no endpoint moves money."""

from __future__ import annotations

import re
import uuid
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.common import tenancy as tenancy_ctx
from pfm.properties.api.urls import urlpatterns
from pfm.properties.infrastructure import models as m
from tests.conftest import make_user

pytestmark = pytest.mark.django_db
B = "/api/v1"


def test_other_household_sees_nothing(
    household: Any, prop: m.ManagedProperty, tenancy: m.Tenancy, other_household: Any
) -> None:
    tenancy_ctx.activate_tenant(other_household["tenant"].id)
    client = APIClient()
    client.force_authenticate(other_household["owner"])
    assert client.get(f"{B}/properties").json()["items"] == []
    for url in (
        f"/properties/{prop.id}",
        f"/properties/{prop.id}/units",
        f"/properties/{prop.id}/tenancies",
        f"/properties/{prop.id}/pnl",
        f"/tenancies/{tenancy.id}",
        f"/tenancies/{tenancy.id}/rent",
        f"/tenancies/{tenancy.id}/deposit",
    ):
        assert client.get(f"{B}{url}").status_code == 404, url
    assert (
        client.post(f"{B}/tenancies/{tenancy.id}/move-out/settle", {}, format="json").status_code
        == 404
    )
    assert m.ManagedProperty.objects.count() == 0 and m.TenantParty.objects.count() == 0


def test_non_members_and_unknown_people_are_refused(
    household: Any, prop: m.ManagedProperty
) -> None:
    outsider = APIClient()
    outsider.force_authenticate(make_user("stranger@example.test"))
    assert outsider.get(f"{B}/properties").status_code in (401, 403)
    assert APIClient().get(f"{B}/properties/{uuid.uuid4()}").status_code in (401, 403)


FORBIDDEN = re.compile(
    r"pay|charge|collect|otp|pin|cvv|password|message|send|notify|whatsapp|sms", re.I
)


def test_no_endpoint_moves_money_or_messages_people() -> None:
    """Paths that initiate or collect a payment, or message staff or vendors, must not exist."""
    for p in urlpatterns:
        assert not FORBIDDEN.search(str(p.pattern)), str(p.pattern)

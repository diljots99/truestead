"""Access rule, schema rules and the no-bureau-access check (T104, FR-004, FR-016)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from rest_framework.test import APIClient

from pfm.audit.infrastructure.models import AuditRecord
from pfm.credit.api import serializers
from pfm.identity.application.membership import add_member
from tests.conftest import make_user
from tests.support.credit import BASE, get, record_report, sample_result

pytestmark = pytest.mark.django_db
ROOT = Path(__file__).resolve().parents[3] / "pfm" / "credit"


@pytest.fixture
def recorded(household: Any, seeded: Any, owner_member: Any) -> Any:
    return record_report(household["owner"], owner_member, seeded.reader, sample_result())


def client_for(user: Any) -> APIClient:
    c = APIClient()
    c.force_authenticate(user)
    return c


def test_another_household_sees_nothing(recorded: Any, other_household: Any) -> None:
    from pfm.common import tenancy

    tenancy.activate_tenant(other_household["tenant"].id)
    c = client_for(other_household["owner"])
    assert get(c, "/reports").data["items"] == []
    assert c.get(f"{BASE}/reports/{recorded.id}").status_code == 404
    assert get(c, "/flags").data["items"] == []


def test_a_member_sees_only_their_own_report(
    household: Any, seeded: Any, owner_member: Any, recorded: Any
) -> None:
    spouse = add_member(make_user("spouse-iso@example.test"), "Spouse")
    c = client_for(spouse.user)
    assert get(c, "/reports").data["items"] == []
    mine = record_report(
        household["owner"],
        spouse.person_id,
        seeded.reader,
        sample_result(report_ref="SYN-SP"),
    )
    assert [r["id"] for r in get(c, "/reports").data["items"]] == [str(mine.id)]
    assert c.get(f"{BASE}/reports/{recorded.id}").status_code == 404
    owner_view = get(client_for(household["owner"]), "/reports").data["items"]
    assert len(owner_view) == 2


def test_no_grant_and_no_bureau_filing_endpoint() -> None:
    from pfm.credit.api import urls

    routes = [str(p.pattern) for p in urls.urlpatterns]
    assert routes
    joined = " ".join(routes)
    for banned in ("grant", "share", "file", "submit-dispute", "login", "credential", "password"):
        assert banned not in joined.replace("external-submissions", "")


def test_write_models_reject_credential_like_fields() -> None:
    for name in dir(serializers):
        obj = getattr(serializers, name)
        fields = getattr(obj, "_declared_fields", {})
        for field in fields:
            assert not re.search(r"password|passcode|pin|otp|login|username|secret|token", field)


def test_tables_hold_no_prediction_product_or_credential_columns() -> None:
    banned = re.compile(
        r"predict|simulat|forecast|product|offer|recommend|password|passcode|otp|login|secret|token"
    )
    for model in apps.get_app_config("credit").get_models():
        for field in model._meta.get_fields():
            assert not banned.search(field.name), (model.__name__, field.name)


def test_the_module_holds_no_network_client() -> None:
    pattern = re.compile(
        r"^\s*(import|from)\s+(requests|httpx|urllib|http\.client|aiohttp|socket)\b", re.M
    )
    for path in ROOT.rglob("*.py"):
        assert not pattern.search(path.read_text(encoding="utf8")), path


def test_changes_leave_audit_records(owner_client: Any, recorded: Any) -> None:
    owner_client.put(f"{BASE}/settings", {"closed_open_delay_days": 5}, format="json")
    actions = set(AuditRecord.objects.values_list("action", flat=True))
    assert {"credit.settings.changed", "credit.report.state_changed"} <= actions
    for record in AuditRecord.objects.filter(action__startswith="credit."):
        blob = str(record.before) + str(record.after)
        assert "ZZZZZ9999Z" not in blob and "9000000000" not in blob

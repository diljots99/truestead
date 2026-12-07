"""Access tokens for the owner's own tools: full platform access as the owner, by scope."""

from __future__ import annotations

from io import StringIO
from pathlib import Path
from typing import Any

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from rest_framework.test import APIClient

from pfm.audit.application.services import AuditActor
from pfm.audit.infrastructure.models import AuditRecord
from pfm.common import tenancy
from pfm.identity.application.membership import Membership, actor_for
from pfm.ingestion.application import assistant

pytestmark = pytest.mark.django_db


def token_for(household: Any, *scopes: str) -> str:
    owner = household["owner"]
    _grant, token = assistant.create_grant(
        actor_for(owner.pk),
        AuditActor("user", str(owner.pk), "api", ""),
        client_name="Test client",
        scopes=list(scopes),
    )
    return token


def bearer(token: str) -> APIClient:
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


def signed_out() -> None:
    tenancy.deactivate_tenant()  # the request must find its household from the token alone


def test_a_read_token_reads_the_platform_as_the_owner(household: Any) -> None:
    token = token_for(household, "platform:read")
    signed_out()
    response = bearer(token).get("/api/v1/people")
    assert response.status_code == 200, response.content
    assert [p["display_name"] for p in response.json()["results"]] == ["Owner"]


def test_a_read_token_cannot_change_anything(household: Any) -> None:
    token = token_for(household, "platform:read")
    signed_out()
    response = bearer(token).post(
        "/api/v1/people",
        {"display_name": "Asha"},
        format="json",
        HTTP_IDEMPOTENCY_KEY="mcp-key-000000000001",
    )
    assert response.status_code == 403
    assert "platform:write" in str(response.json())


def test_a_write_token_changes_records_and_is_audited_on_the_assistant_channel(
    household: Any,
) -> None:
    token = token_for(household, "platform:read", "platform:write")
    signed_out()
    client = bearer(token)
    created = client.post(
        "/api/v1/people",
        {"display_name": "Asha Rao", "relationship": "spouse"},
        format="json",
        HTTP_IDEMPOTENCY_KEY="mcp-key-000000000002",
    )
    assert created.status_code == 201, created.content
    tenancy.activate_tenant(household["tenant"].id)
    record = AuditRecord.objects.filter(object_type="person").order_by("-sequence").first()
    assert record is not None
    assert record.channel == "assistant" and record.request_id.startswith("grant:")
    assert record.actor_id == str(household["owner"].pk)


def test_a_token_without_a_platform_scope_does_not_open_the_platform(household: Any) -> None:
    token = token_for(household, "readers:read")
    signed_out()
    assert bearer(token).get("/api/v1/people").status_code in (401, 403)


def test_garbage_and_foreign_bearers_fall_through(household: Any) -> None:
    signed_out()
    assert bearer("not-a-token").get("/api/v1/people").status_code in (401, 403)
    assert bearer("tsa_zz.x").get("/api/v1/people").status_code in (401, 403)


def test_a_revoked_token_stops_working(household: Any) -> None:
    owner = household["owner"]
    grant, token = assistant.create_grant(
        actor_for(owner.pk),
        AuditActor("user", str(owner.pk), "api", ""),
        client_name="x",
        scopes=["platform:read"],
    )
    assistant.revoke(actor_for(owner.pk), AuditActor("user", str(owner.pk), "api", ""), grant.id)
    signed_out()
    assert bearer(token).get("/api/v1/people").status_code in (401, 403)


def test_a_token_dies_when_its_maker_stops_being_the_owner(household: Any) -> None:
    token = token_for(household, "platform:read")
    Membership.objects.filter(user=household["owner"]).update(active=False)
    signed_out()
    assert bearer(token).get("/api/v1/people").status_code in (401, 403)


def test_a_token_with_a_non_user_maker_is_refused(household: Any) -> None:
    owner = household["owner"]
    grant, token = assistant.create_grant(
        actor_for(owner.pk),
        AuditActor("user", str(owner.pk), "api", ""),
        client_name="x",
        scopes=["platform:read"],
    )
    type(grant).objects.filter(id=grant.id).update(granted_by="system")
    signed_out()
    assert bearer(token).get("/api/v1/people").status_code in (401, 403)


def test_a_person_using_the_app_is_still_audited_as_before(
    owner_client: Any, household: Any
) -> None:
    owner_client.post(
        "/api/v1/people",
        {"display_name": "Bela"},
        format="json",
        HTTP_IDEMPOTENCY_KEY="mcp-key-000000000003",
    )
    record = AuditRecord.objects.filter(object_type="person").order_by("-sequence").first()
    assert record is not None and record.channel == "api"


def test_create_mcp_token_writes_a_file_and_never_prints_the_token(
    household: Any, settings: Any, tmp_path: Path
) -> None:
    settings.BASE_DIR = tmp_path / "backend"
    out = StringIO()
    call_command("create_mcp_token", email=household["owner"].email, write=True, stdout=out)
    written = (tmp_path / ".env.local-token").read_text(encoding="utf-8")
    token = written.split("TRUESTEAD_TOKEN=")[1].strip()
    assert token.startswith("tsa_") and token not in out.getvalue()
    assert "read and write" in out.getvalue()
    call_command("create_mcp_token", email=household["owner"].email, stdout=out)
    assert "read-only" in out.getvalue()


def test_create_mcp_token_refuses_strangers_and_bad_lifetimes(household: Any) -> None:
    with pytest.raises(CommandError, match="No household owner"):
        call_command("create_mcp_token", email="nobody@example.test", stdout=StringIO())
    stranger = get_user_model().objects.create_user("lone@example.test", "lone@example.test", "x")
    assert stranger.pk
    with pytest.raises(CommandError, match="No household owner"):
        call_command("create_mcp_token", email="lone@example.test", stdout=StringIO())
    with pytest.raises(CommandError, match="between 1 and 90"):
        call_command(
            "create_mcp_token", email=household["owner"].email, days=500, stdout=StringIO()
        )

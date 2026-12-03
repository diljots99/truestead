"""Households, memberships, middleware tenant activation, re-auth permission, dev seed command."""

from __future__ import annotations

from io import StringIO
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import RequestFactory

from pfm.common import middleware as mw
from pfm.common import tenancy
from pfm.identity.application import auth
from pfm.identity.application.membership import actor_for, current_tenant, user_tenant_id
from pfm.ledger.infrastructure.models import LedgerAccount

pytestmark = pytest.mark.django_db


def test_household_creation_bootstraps_system_accounts(household: Any) -> None:
    assert current_tenant().name == "Sample household"
    assert (
        LedgerAccount.objects.filter(is_system=True).count() == 12
    )  # nine from F01 plus F02 SYS-TDS and SYS-FX-RESULT
    actor = actor_for(household["owner"].pk)
    assert actor.is_owner


def test_user_tenant_lookup_works_before_a_tenant_is_active(household: Any) -> None:
    tenancy.deactivate_tenant()
    assert user_tenant_id(household["owner"].pk) == household["tenant"].id
    assert user_tenant_id(999999) is None


def test_middleware_activates_and_clears_the_tenant(household: Any) -> None:
    tenancy.deactivate_tenant()
    seen: dict[str, Any] = {}

    def view(request: Any) -> Any:
        seen["tenant"] = tenancy.get_current_tenant_id()
        return "ok"

    request = RequestFactory().get("/")
    request.user = household["owner"]
    assert mw.TenantMiddleware(view)(request) == "ok"
    assert seen["tenant"] == household["tenant"].id
    assert tenancy.get_current_tenant_id() is None


def test_middleware_passes_through_anonymous_requests() -> None:
    from django.contrib.auth.models import AnonymousUser

    request = RequestFactory().get("/")
    request.user = AnonymousUser()
    assert mw.TenantMiddleware(lambda r: "anon")(request) == "anon"


def test_reauth_permission(monkeypatch: Any) -> None:
    perm = auth.RequiresRecentReauth()
    request = type("R", (), {"_request": object()})()
    monkeypatch.setattr(auth, "recently_authenticated", lambda r: False)
    with pytest.raises(auth.ReauthenticationRequired):
        perm.has_permission(request, None)
    monkeypatch.setattr(auth, "recently_authenticated", lambda r: True)
    assert perm.has_permission(request, None)


def test_recently_authenticated_reads_allauth_state(household: Any) -> None:
    request = RequestFactory().get("/")
    request.user = household["owner"]
    request.session = {}  # type: ignore[assignment]
    assert auth.recently_authenticated(request) is False


def test_seed_dev_household(db: None, settings: Any, tmp_path: Path, fixed_clock: Any) -> None:
    settings.BASE_DIR = tmp_path / "backend"
    out = StringIO()
    call_command("seed_dev_household", stdout=out)
    assert "written to .env.dev-users" in out.getvalue()
    creds = (tmp_path / ".env.dev-users").read_text(encoding="utf-8")
    assert "OWNER_PASSWORD=" in creds and "MEMBER_PASSWORD=" in creds
    with pytest.raises(CommandError):
        call_command("seed_dev_household", stdout=StringIO())

"""The development admin lists every model, hides secrets and reads across households."""

from __future__ import annotations

import re
from typing import Any

import pytest
from django.apps import apps
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import RequestFactory

from pfm.common import dev_admin, tenancy
from pfm.common.db import APPEND_ONLY_TABLES, NO_DELETE_TABLES, SHARED_READONLY_TABLES
from pfm.common.tenancy import TenantOwnedModel
from pfm.identity.infrastructure.models import Tenant
from tests.conftest import make_user

SECRET = re.compile(r"password|secret|hash|cipher|encrypt|_enc$|sealed|session_data", re.I)


@pytest.fixture
def site() -> admin.AdminSite:
    fresh = admin.AdminSite(name="test-admin")
    dev_admin.register_all(fresh)
    return fresh


@pytest.fixture
def superuser_request(db: None) -> Any:
    user = make_user("super@example.test")
    user.is_staff = user.is_superuser = True
    user.save()
    request = RequestFactory().get("/admin/")
    request.user = user
    return request


def test_every_model_of_every_app_is_listed(site: admin.AdminSite) -> None:
    listed = set(site._registry)
    assert listed == set(apps.get_models())
    labels = {m._meta.label for m in listed}
    assert {"identity.Tenant", "identity.Membership", "identity.Person", "auth.User"} <= labels
    assert len(listed) > 300


def test_no_page_shows_a_secret(site: admin.AdminSite, superuser_request: Any) -> None:
    from django.db import models

    for model, model_admin in site._registry.items():
        shown = set(model_admin.get_fields(superuser_request)) | set(model_admin.list_display)
        for name in shown - {"__str__"}:
            field = model._meta.get_field(name)
            assert not isinstance(field, models.BinaryField), (model, name)
            assert not SECRET.search(name), (model, name)
    user_fields = set(site._registry[get_user_model()].get_fields(superuser_request))
    assert "password" not in user_fields


def test_known_secrets_are_hidden_whatever_their_name(site: admin.AdminSite) -> None:
    session = apps.get_model("sessions", "Session")
    assert dev_admin.visible_fields(session) == ["expire_date"]
    authenticator = apps.get_model("mfa", "Authenticator")
    assert "data" not in dev_admin.visible_fields(authenticator)
    assert "key" not in dev_admin.visible_fields(apps.get_model("account", "EmailConfirmation"))
    share_link = apps.get_model("reporting", "ShareLink")
    assert {"token_hash", "password_hash"}.isdisjoint(dev_admin.visible_fields(share_link))
    grant = apps.get_model("ingestion", "AssistantGrant")
    assert "token_hash" not in dev_admin.visible_fields(grant)


def test_ledger_write_once_and_household_tables_are_view_only(
    site: admin.AdminSite, superuser_request: Any
) -> None:
    write_once = {*NO_DELETE_TABLES, *APPEND_ONLY_TABLES, *SHARED_READONLY_TABLES}
    checked = 0
    for model, model_admin in site._registry.items():
        guarded = model._meta.db_table in write_once or issubclass(model, TenantOwnedModel)
        if guarded or model is Tenant:
            checked += 1
            assert not model_admin.has_add_permission(superuser_request), model
            assert not model_admin.has_change_permission(superuser_request, None), model
            assert not model_admin.has_delete_permission(superuser_request, None), model
    assert checked > 300
    assert {"journal_entry", "journal_line", "audit_record"} <= {
        m._meta.db_table for m in site._registry if m._meta.db_table in write_once
    }


def test_users_are_editable_without_a_password_or_add_or_delete(
    site: admin.AdminSite, superuser_request: Any
) -> None:
    user_admin = site._registry[get_user_model()]
    assert user_admin.has_change_permission(superuser_request, None)
    assert not user_admin.has_add_permission(superuser_request)
    assert not user_admin.has_delete_permission(superuser_request, None)
    email_admin = site._registry[apps.get_model("account", "EmailAddress")]
    assert email_admin.has_change_permission(superuser_request, None)
    assert not email_admin.has_add_permission(superuser_request)


def test_the_list_pages_render_for_a_model_of_each_kind(
    site: admin.AdminSite, superuser_request: Any
) -> None:
    for model in (
        Tenant,
        get_user_model(),
        apps.get_model("sessions", "Session"),
        apps.get_model("ledger", "JournalEntry"),
    ):
        tenancy.deactivate_tenant()
        # The scoped manager would refuse with no household active; the admin must not use it.
        assert site._registry[model].get_queryset(superuser_request).count() >= 0


# ---- the request path: a superuser reads every household, nobody else does


def _admin_enabled(settings: Any) -> bool:
    return bool(
        settings.ENABLE_DJANGO_ADMIN
        and "pfm.common.dev_admin.DevCrossTenantAdminMiddleware" in settings.MIDDLEWARE
    )


def test_a_superuser_sees_every_household_in_the_admin_and_the_api_stays_isolated(
    household: Any, other_household: Any, client: Any, settings: Any
) -> None:
    if not _admin_enabled(settings):  # pragma: no cover - only when the admin is switched off
        pytest.skip("The development admin is switched off here.")
    tenancy.deactivate_tenant()
    # Row-level security applies to this connection (the application role): no household, no rows.
    assert Tenant._base_manager.count() == 0
    staff = household["owner"]
    staff.is_staff = staff.is_superuser = True
    staff.save()
    client.force_login(staff)
    page = client.get("/admin/identity/tenant/")
    assert page.status_code == 200
    body = page.content.decode()
    assert "Sample household" in body and "Other household" in body
    # The role was put back after the admin request, so the API is as isolated as ever.
    with connection.cursor() as cursor:
        cursor.execute("SELECT current_user")
        assert cursor.fetchone()[0] == settings.APP_DB_ROLE
    assert Tenant._base_manager.count() == 0


def test_an_ordinary_user_gets_no_cross_household_reach(
    household: Any, other_household: Any, client: Any, settings: Any
) -> None:
    if not _admin_enabled(settings):  # pragma: no cover - only when the admin is switched off
        pytest.skip("The development admin is switched off here.")
    tenancy.deactivate_tenant()
    client.force_login(household["owner"])  # not staff
    assert client.get("/admin/identity/tenant/").status_code == 302  # sent to the admin sign-in
    # A signed-in non-staff user's API call is limited to their own household as before.
    client.force_login(household["owner"])
    assert "Other household" not in client.get("/api/v1/people").content.decode()


def test_the_middleware_leaves_other_paths_and_non_superusers_alone(
    household: Any, settings: Any
) -> None:
    seen: list[str] = []

    def view(request: Any) -> Any:
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_user")
            seen.append(cursor.fetchone()[0])
        return object()

    middleware = dev_admin.DevCrossTenantAdminMiddleware(view)
    plain = RequestFactory().get("/api/v1/people")
    plain.user = household["owner"]
    middleware(plain)
    anonymous = RequestFactory().get("/admin/")
    middleware(anonymous)  # no user attribute at all
    not_staff = RequestFactory().get("/admin/")
    not_staff.user = household["owner"]
    middleware(not_staff)
    assert seen == [settings.APP_DB_ROLE] * 3


def test_the_middleware_does_nothing_when_the_connection_never_stepped_down(
    household: Any, as_owner_role: None, settings: Any
) -> None:
    seen: list[str] = []

    def view(request: Any) -> Any:
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_user")
            seen.append(cursor.fetchone()[0])
        return object()

    staff = household["owner"]
    staff.is_staff = staff.is_superuser = True
    request = RequestFactory().get("/admin/")
    request.user = staff
    dev_admin.DevCrossTenantAdminMiddleware(view)(request)
    with connection.cursor() as cursor:
        cursor.execute("SELECT session_user")
        assert seen == [cursor.fetchone()[0]]

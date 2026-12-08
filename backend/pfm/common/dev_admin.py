"""Development-only Django admin: every model, read across households, free of secrets.

Nothing here runs unless `ENABLE_DJANGO_ADMIN` is on (`pfm/common/admin.py`), and the cross-
household read below is only installed when DEBUG is on too (`config/settings.py`). It is a tool
for the owner of a laptop install to look at their own data, not a feature of the product.

Rules this module enforces:

1. **Every model of every app is listed**, including the household (`Tenant`), users, memberships
   and people.
2. **View only for anything the product guards.** Tenant-owned rows cannot be saved from the admin
   (a save needs an active household), and the ledger, append-only and shared reference tables
   are read-only for the application role (`pfm.common.db`), so the admin offers no add, change
   or delete on them. Only the sign-in models (users, groups, e-mail addresses) are editable.
3. **Secrets never show**: password hashes, token hashes, ciphertext, wrapped keys, blind indexes,
   session data and one-time keys are left out of every list and detail page.
4. **A superuser reads across households** (`DevCrossTenantAdminMiddleware`). Normal API requests
   keep row-level security exactly as before.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from django.apps import apps
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import connection, models
from django.http import HttpRequest, HttpResponse

# Field names that hold or derive from a secret. Binary columns (ciphertext, wrapped keys, blind
# indexes) are always hidden whatever their name.
SECRET_NAME = re.compile(
    r"password|secret|token|hash|cipher|encrypt|_enc$|sealed|session_data|session_key|credential",
    re.IGNORECASE,
)
# Secrets that carry an innocent name.
SECRET_FIELDS = {
    ("account.emailconfirmation", "key"),
    ("mfa.authenticator", "data"),
    ("common.idempotencykey", "key"),
    ("common.idempotencykey", "response_body"),
}
LIST_COLUMNS = 6


def is_secret(model: type[models.Model], field: models.Field[Any, Any]) -> bool:
    return (
        isinstance(field, models.BinaryField)
        or bool(SECRET_NAME.search(field.name))
        or (model._meta.label_lower, field.name) in SECRET_FIELDS
    )


def visible_fields(model: type[models.Model]) -> list[str]:
    return [f.name for f in model._meta.concrete_fields if not is_secret(model, f)]


class DevCrossTenantAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """DEVELOPMENT ONLY. Lists a model across every household, without secrets, view only."""

    show_full_result_count = False
    list_per_page = 50

    def get_queryset(self, request: HttpRequest) -> models.QuerySet[Any]:
        # The base manager is unscoped: the household-scoped default manager would refuse to run
        # here because no household is active for a cross-household listing.
        queryset: models.QuerySet[Any] = self.model._base_manager.get_queryset()
        return queryset

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


def admin_class_for(model: type[models.Model]) -> type[admin.ModelAdmin]:  # type: ignore[type-arg]
    names = visible_fields(model)
    columns = [n for n in names if n != "tenant_id"][: LIST_COLUMNS - 1]
    if "tenant_id" in names:  # which household a row belongs to, next to its id
        columns.insert(1, "tenant_id")
    attrs: dict[str, Any] = {
        "fields": names,
        "readonly_fields": names,
        "list_display": columns,
        "__doc__": f"Cross-household, view-only admin for {model._meta.label}.",
    }
    return type(f"{model.__name__}DevAdmin", (DevCrossTenantAdmin,), attrs)


class UserDevAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    """Users: switch staff, superuser and active flags. No password field, no add, no delete."""

    fields = ("username", "email", "is_active", "is_staff", "is_superuser", "last_login")
    readonly_fields = ("username", "email", "last_login")
    list_display = ("username", "email", "is_active", "is_staff", "is_superuser", "last_login")
    list_filter = ("is_active", "is_staff", "is_superuser")
    search_fields = ("username", "email")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


class EmailAddressDevAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    fields = ("user", "email", "verified", "primary")
    readonly_fields = ("user",)
    list_display = ("email", "user", "verified", "primary")
    search_fields = ("email",)

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False


def register_all(site: admin.AdminSite) -> None:
    """List every model on `site`, replacing what an app registered with a safe version."""
    custom: dict[str, type[admin.ModelAdmin]] = {  # type: ignore[type-arg]
        get_user_model()._meta.label_lower: UserDevAdmin,
        "account.emailaddress": EmailAddressDevAdmin,
        Group._meta.label_lower: admin.ModelAdmin,
    }
    for model in apps.get_models():
        if site.is_registered(model):
            site.unregister(model)
        site.register(model, custom.get(model._meta.label_lower) or admin_class_for(model))


class DevCrossTenantAdminMiddleware:
    """DEVELOPMENT ONLY. Lets a superuser's admin pages read every household.

    Row-level security keys every row on the session's `app.tenant_id`. For `/admin/` requests by a
    signed-in superuser this drops back from the application role to the role the connection logged
    in as (the owner role in development, which is exempt from row-level security), and puts the
    application role back afterwards. Every other request, including all of `/api/`, is untouched.

    If the login role is itself the restricted application role it cannot step up, so the admin
    shows no rows: isolation fails closed, it is not worked around.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        user = getattr(request, "user", None)
        if not (
            request.path.startswith("/admin/")
            and user is not None
            and user.is_authenticated
            and user.is_superuser
            and user.is_staff
        ):
            return self.get_response(request)
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_user, session_user")
            acting, login = cursor.fetchone()
            if acting == login:
                return self.get_response(request)
            cursor.execute("RESET ROLE")
        try:
            return self.get_response(request)
        finally:
            with connection.cursor() as cursor:
                cursor.execute(f"SET ROLE {connection.ops.quote_name(acting)}")

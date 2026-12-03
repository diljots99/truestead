"""Tenant context: fail-closed managers plus PostgreSQL row-level security (research R7).

The current household lives in a contextvar. `activate_tenant` also sets the database session
setting `app.tenant_id`, which every RLS policy reads. With no tenant active, scoped querysets
raise and RLS returns no rows: both layers fail closed.
"""

from __future__ import annotations

import contextvars
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from django.db import connection, models

_current_tenant: contextvars.ContextVar[uuid.UUID | None] = contextvars.ContextVar(
    "current_tenant", default=None
)


class TenantNotSet(RuntimeError):
    """Raised when tenant-owned data is touched with no household in context."""


def current_tenant_id() -> uuid.UUID:
    tenant_id = _current_tenant.get()
    if tenant_id is None:
        raise TenantNotSet("No household is active for this request")
    return tenant_id


def get_current_tenant_id() -> uuid.UUID | None:
    return _current_tenant.get()


def _set_db_tenant(value: str) -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT set_config('app.tenant_id', %s, false)", [value])


def activate_tenant(tenant_id: uuid.UUID) -> contextvars.Token[uuid.UUID | None]:
    token = _current_tenant.set(tenant_id)
    _set_db_tenant(str(tenant_id))
    return token


def deactivate_tenant(token: contextvars.Token[uuid.UUID | None] | None = None) -> None:
    if token is not None:
        _current_tenant.reset(token)
    else:
        _current_tenant.set(None)
    current = _current_tenant.get()  # whatever was active before (nested use, tests)
    _set_db_tenant(str(current) if current else "")


@contextmanager
def tenant_context(tenant_id: uuid.UUID) -> Iterator[uuid.UUID]:
    """Run a block for one household (Celery tasks, management commands, tests)."""
    previous = _current_tenant.get()
    token = activate_tenant(tenant_id)
    try:
        yield tenant_id
    finally:
        _current_tenant.reset(token)
        _set_db_tenant(str(previous) if previous else "")


class TenantScopedQuerySet(models.QuerySet[Any]):
    pass


class TenantScopedManager(models.Manager[Any]):
    """Default manager for tenant-owned models: filters by the active tenant or raises."""

    def get_queryset(self) -> models.QuerySet[Any]:
        return super().get_queryset().filter(tenant_id=current_tenant_id())


class TenantOwnedModel(models.Model):
    tenant_id = models.UUIDField(db_index=True, editable=False)

    objects = TenantScopedManager()
    unscoped = models.Manager()  # migrations, admin tooling and cross-tenant tests only

    class Meta:
        abstract = True
        base_manager_name = "unscoped"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if self.tenant_id is None:
            self.tenant_id = current_tenant_id()
        elif self.tenant_id != current_tenant_id():
            raise TenantNotSet("Cannot write a record for another household")
        super().save(*args, **kwargs)

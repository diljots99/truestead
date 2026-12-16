"""Household membership services: the identity module's public interface."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from django.db import connection, transaction

from pfm.common import memo
from pfm.common.ids import uuid7
from pfm.common.tenancy import current_tenant_id, tenant_context
from pfm.identity.infrastructure.models import Membership, Person, Tenant

__all__ = ["Actor", "Membership", "Person", "actor_for", "add_member", "create_household"]


@dataclass(frozen=True)
class Actor:
    """Who is acting: the user, their role in the household, and their Person record."""

    user_id: int
    role: str
    person_id: uuid.UUID

    @property
    def is_owner(self) -> bool:
        return self.role == Membership.Role.OWNER


def reader_for(acting_person: uuid.UUID | None) -> Actor:
    """The actor a read-only source filters visibility for: nobody means the owner, who sees all."""
    if acting_person is None:
        return Actor(user_id=0, role=Membership.Role.OWNER, person_id=uuid.UUID(int=0))
    return Actor(user_id=0, role=Membership.Role.MEMBER, person_id=acting_person)


def user_tenant_id(user_id: int) -> uuid.UUID | None:
    """Look up the user's household before any tenant is active (SECURITY DEFINER function)."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT user_tenant_id(%s)", [user_id])
        row = cursor.fetchone()
    return row[0] if row and row[0] else None


def resolve_request_tenant(request: Any) -> uuid.UUID | None:
    return user_tenant_id(request.user.pk)


def actor_for(user_id: int) -> Actor:
    membership = Membership.objects.get(user_id=user_id, active=True)
    return Actor(user_id=user_id, role=membership.role, person_id=membership.person_id)


@transaction.atomic
def owner_actor() -> Actor | None:
    """The household owner as an Actor, for work the system does on the owner's behalf (such as
    linking two sides of a transfer that match beyond doubt). None if there is no active owner."""
    row = Membership.objects.filter(role=Membership.Role.OWNER, active=True).first()
    return Actor(row.user_id, row.role, row.person_id) if row else None


def create_household(name: str, owner_user: Any, owner_name: str) -> Tenant:
    """Create a household with its owner. Bootstraps ledger data through registered hooks."""
    tenant_id = uuid7()
    with tenant_context(tenant_id):
        tenant = Tenant.objects.create(id=tenant_id, name=name)
        person = Person.objects.create(display_name=owner_name, kind=Person.Kind.HOUSEHOLD_MEMBER)
        Membership.objects.create(user=owner_user, role=Membership.Role.OWNER, person=person)
        for hook in _household_created_hooks:
            hook(tenant_id)
    return tenant


@transaction.atomic
def add_member(user: Any, display_name: str) -> Membership:
    person = Person.objects.create(display_name=display_name, kind=Person.Kind.HOUSEHOLD_MEMBER)
    membership: Membership = Membership.objects.create(
        user=user, role=Membership.Role.MEMBER, person=person
    )
    return membership


def current_tenant() -> Tenant:
    tenant_id = current_tenant_id()
    return memo.cached(("tenant", tenant_id), lambda: Tenant.objects.get(id=tenant_id))


_household_created_hooks: list[Any] = []
_forecast_seed_hooks: list[Any] = []


def on_household_created(hook: Any) -> None:
    """Other modules register bootstrap work (system accounts, categories) without import cycles."""
    _household_created_hooks.append(hook)


def on_seed_forecast_history(hook: Any) -> None:
    """Register a callback run by `seed_dev_household --with-forecast-history`."""
    _forecast_seed_hooks.append(hook)


def run_forecast_seed_hooks(actor: Actor) -> None:
    for hook in _forecast_seed_hooks:
        hook(actor)


def member_names(user_ids: list[str]) -> dict[str, str]:
    """Display names for audit history, keyed by the user id as the audit log stores it."""
    ids = [int(u) for u in user_ids if u.isdigit()]
    return {
        str(m.user_id): m.person.display_name
        for m in Membership.objects.filter(user_id__in=ids).select_related("person")
    }


def active_person_name(person_id: uuid.UUID) -> str | None:
    """The display name of an active person in this household, or None (split receivables)."""
    person = Person.objects.filter(id=person_id, active=True).first()
    return person.display_name if person else None


def all_tenant_ids() -> list[uuid.UUID]:
    """Every household id, for system jobs. A SECURITY DEFINER function lists them past RLS."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT id FROM all_tenant_ids()")
        return [row[0] for row in cursor.fetchall()]


def period_locking_enabled() -> bool:
    return bool(current_tenant().period_locking_enabled)


def set_period_locking(enabled: bool) -> None:
    Tenant.objects.filter(id=current_tenant_id()).update(period_locking_enabled=enabled)

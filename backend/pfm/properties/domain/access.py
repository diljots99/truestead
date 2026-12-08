"""Access policy for outside people (research R11). Default deny; a grant never widens access."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from uuid import UUID

AREAS = (
    "pnl",
    "rent",
    "costs",
    "tickets",
    "documents",
    "tenancy",
    "bills",
    "meters",
    "staff",
    "vendors",
    "grants",
)
LEVELS = ("read", "write")
ROLES = ("co_owner", "property_manager", "tenant")
TENANT_AREAS = ("tenancy", "rent", "bills", "documents")


@dataclass(frozen=True)
class AreaGrant:
    area: str
    level: str


@dataclass(frozen=True)
class Grant:
    role: str
    property_id: UUID
    areas: tuple[AreaGrant, ...]
    status: str  # invited | active | expired | revoked
    expires_on: date | None = None
    tenancy_id: UUID | None = None
    unit_id: UUID | None = None


@dataclass(frozen=True)
class Resource:
    property_id: UUID
    area: str
    tenancy_id: UUID | None = None
    unit_id: UUID | None = None


class GrantError(ValueError):
    pass


def validate_areas(role: str, areas: Iterable[AreaGrant]) -> tuple[AreaGrant, ...]:
    out = tuple(areas)
    if role not in ROLES:
        raise GrantError("Unknown role")
    for a in out:
        if a.area not in AREAS or a.level not in LEVELS:
            raise GrantError("Unknown area or level")
        if role == "tenant" and a.area not in TENANT_AREAS:
            raise GrantError("A tenant can be given only their own tenancy areas")
    if len({a.area for a in out}) != len(out):
        raise GrantError("An area can appear only once")
    return out


def is_live(grant: Grant, today: date) -> bool:
    if grant.status != "active":
        return False
    return grant.expires_on is None or today <= grant.expires_on


def decide(grant: Grant | None, action: str, resource: Resource, today: date) -> bool:
    """True only when an active, unexpired grant covers this property, scope, area and level."""
    if grant is None or action not in LEVELS or resource.area not in AREAS:
        return False
    if not is_live(grant, today) or grant.property_id != resource.property_id:
        return False
    if grant.role == "tenant":
        if grant.tenancy_id is None or resource.tenancy_id != grant.tenancy_id:
            return False
    elif grant.tenancy_id is not None and resource.tenancy_id not in (None, grant.tenancy_id):
        return False
    if grant.unit_id is not None and resource.unit_id not in (None, grant.unit_id):
        return False
    for a in grant.areas:
        if a.area == resource.area:
            return action == "read" or a.level == "write"
    return False


def within_manager_grant(manager: Grant, new_role: str, new_areas: Sequence[AreaGrant]) -> bool:
    """A manager may grant tenant access only inside the areas they hold themselves."""
    if manager.role != "property_manager" or new_role != "tenant":
        return False
    held = {a.area: a.level for a in manager.areas}
    for a in new_areas:
        level = held.get(a.area)
        if level is None or (a.level == "write" and level != "write"):
            return False
    return True

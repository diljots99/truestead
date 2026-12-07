# mypy: disable-error-code="no-any-return"
"""Grants for outside people and their pending entries (T027, T041).

Grants are append-only versions: a change or a revoke inserts a new row that supersedes the old.
OQ-14 interim rule: pending co-owner entries are labelled Inferred, shown on the Access tab and in
the co-owner's own view, and are not in the P&L; they post nothing until the owner confirms.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from django.db import transaction

from pfm.properties.application.audit import AuditActor, audit
from pfm.properties.application.errors import Conflict, Invalid, NotFound
from pfm.properties.domain import access
from pfm.properties.infrastructure import models as m


def to_domain(row: m.PropertyGrant) -> access.Grant:
    return access.Grant(
        role=row.role,
        property_id=row.property_id,
        areas=tuple(access.AreaGrant(a["area"], a["level"]) for a in row.areas),
        status=row.status,
        expires_on=row.expires_on,
        tenancy_id=row.tenancy_id,
        unit_id=row.unit_id,
    )


def current(row: m.PropertyGrant) -> m.PropertyGrant:
    """The newest version in the chain that starts at `row`."""
    while True:
        nxt = m.PropertyGrant.objects.filter(supersedes_id=row.id).first()
        if nxt is None:
            return row
        row = nxt


def get_grant(grant_id: uuid.UUID) -> m.PropertyGrant:
    try:
        return current(m.PropertyGrant.objects.get(id=grant_id))
    except m.PropertyGrant.DoesNotExist as exc:
        raise NotFound("That grant does not exist.") from exc


@transaction.atomic
def create_grant(
    actor: AuditActor,
    prop: m.ManagedProperty,
    principal_type: str,
    principal_id: uuid.UUID,
    role: str,
    areas: list[dict[str, str]],
    granted_by: uuid.UUID,
    expires_on: dt.date | None = None,
    tenancy_id: uuid.UUID | None = None,
    unit_id: uuid.UUID | None = None,
    manager: m.PropertyGrant | None = None,
) -> m.PropertyGrant:
    if principal_type not in ("guest", "member"):
        raise Invalid("The principal is a guest or a member.")
    try:
        valid = access.validate_areas(
            role, [access.AreaGrant(a["area"], a["level"]) for a in areas]
        )
    except (access.GrantError, KeyError) as exc:
        raise Invalid(str(exc) or "Each area needs a name and a level.") from exc
    if role == "tenant" and tenancy_id is None:
        raise Invalid("A tenant grant is for one tenancy.")
    if manager is not None and not access.within_manager_grant(
        to_domain(current(manager)), role, valid
    ):
        raise Invalid("A manager can give a tenant only the access they hold themselves.")
    row = m.PropertyGrant.objects.create(
        principal_type=principal_type, principal_id=principal_id, role=role, property=prop,
        unit_id=unit_id, tenancy_id=tenancy_id,
        areas=[{"area": a.area, "level": a.level} for a in valid],
        expires_on=expires_on, status="invited", granted_by=granted_by,
        created_by=str(actor.actor_id),
    )  # fmt: skip
    audit(actor, "grant.create", "property_grant", row.id, None, {"role": role})
    return row


def _new_version(actor: AuditActor, row: m.PropertyGrant, **changes: Any) -> m.PropertyGrant:
    row = current(row)
    fields: dict[str, Any] = {
        "principal_type": row.principal_type, "principal_id": row.principal_id, "role": row.role,
        "property": row.property, "unit_id": row.unit_id, "tenancy_id": row.tenancy_id,
        "areas": row.areas, "expires_on": row.expires_on, "status": row.status,
        "granted_by": row.granted_by, "version": row.version + 1, "supersedes_id": row.id,
        "created_by": str(actor.actor_id),
    }  # fmt: skip
    fields.update(changes)
    return m.PropertyGrant.objects.create(**fields)


@transaction.atomic
def activate(actor: AuditActor, grant: m.PropertyGrant) -> m.PropertyGrant:
    row = current(grant)
    if row.status != "invited":
        raise Conflict("Only an invited grant can be activated.")
    new = _new_version(actor, row, status="active")
    audit(actor, "grant.activate", "property_grant", new.id)
    return new


@transaction.atomic
def revoke(actor: AuditActor, grant: m.PropertyGrant) -> m.PropertyGrant:
    row = current(grant)
    if row.status in ("revoked", "expired"):
        raise Conflict("This grant has already ended.")
    new = _new_version(actor, row, status="revoked")
    audit(actor, "grant.revoke", "property_grant", new.id)
    return new


@transaction.atomic
def expire_due(actor: AuditActor, today: dt.date) -> int:
    """Nightly: mark grants past their expiry; their sessions die on the next request."""
    count = 0
    for row in m.PropertyGrant.objects.filter(
        status__in=["invited", "active"], expires_on__lt=today
    ):
        if current(row).id == row.id:
            _new_version(actor, row, status="expired")
            count += 1
    return count


@transaction.atomic
def submit_pending(
    actor: AuditActor,
    prop: m.ManagedProperty,
    area: str,
    payload: dict[str, Any],
    submitted_by: uuid.UUID,
) -> m.PendingEntry:
    if area not in access.AREAS:
        raise Invalid("Choose an area from the list.")
    row = m.PendingEntry.objects.create(
        property=prop, area=area, payload=payload, submitted_by=submitted_by,
        created_by=str(actor.actor_id),
    )  # fmt: skip
    audit(actor, "pending.submit", "pending_property_entry", row.id)
    return row


@transaction.atomic
def decide_pending(actor: AuditActor, entry: m.PendingEntry, confirm: bool) -> m.PendingEntry:
    if entry.status != "pending":
        raise Conflict("This entry has already been decided.")
    entry.status = "confirmed" if confirm else "rejected"
    if confirm:
        entry.status_fact = "Confirmed"
    entry.save()
    audit(
        actor, "pending.decide", "pending_property_entry", entry.id, None, {"status": entry.status}
    )
    return entry

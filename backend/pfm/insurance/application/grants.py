"""Access grants (FR-022, research R15): owner-issued, area-limited, expiring and revocable."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.identity.application.membership import Actor
from pfm.insurance.application import access, errors
from pfm.insurance.application.ports import get_ports
from pfm.insurance.domain.types import AREAS
from pfm.insurance.infrastructure.models import Policy, PolicyAccessGrant, PolicyAccessGrantArea

GUEST_DAYS = 90


def status_of(grant: PolicyAccessGrant, now: dt.datetime) -> str:
    if grant.status == "revoked":
        return "revoked"
    if grant.expires_at is not None and grant.expires_at <= now:
        return "expired"
    return "active"


def grant_json(grant: PolicyAccessGrant, now: dt.datetime) -> dict[str, Any]:
    return {
        "id": str(grant.id),
        "grantee_person_id": str(grant.grantee_person_id),
        "granted_by": str(grant.granted_by),
        "expires_at": grant.expires_at,
        "status": status_of(grant, now),
        "revoked_at": grant.revoked_at,
        "areas": [
            {"policy_id": str(a.policy_id), "area": a.area, "access": a.access}
            for a in PolicyAccessGrantArea.objects.filter(grant=grant).order_by("policy_id", "area")
        ],
    }


def _areas(items: list[dict[str, Any]]) -> list[tuple[Policy, str, str]]:
    out = []
    for item in items:
        policy = Policy.objects.filter(id=item["policy_id"]).first()
        if policy is None:
            raise errors.NotFound("No such policy.")
        if item["area"] not in AREAS or item.get("access", "read") not in ("read", "read_write"):
            raise errors.Invalid(
                "Choose details, premiums, claims, documents or nominees, "
                "as read or read and write."
            )
        out.append((policy, item["area"], item.get("access", "read")))
    if not out:
        raise errors.Invalid("Choose at least one policy and part of it to share.")
    return out


@transaction.atomic
def create(
    actor: Actor, audit: AuditActor, data: dict[str, Any], now: dt.datetime
) -> PolicyAccessGrant:
    access.require_owner(actor)
    person = get_ports().people.get_person(data["grantee_person_id"])
    if person is None:
        raise errors.Invalid(
            "Choose a person from this household. Add them as a guest first if they are outside it."
        )
    if data["grantee_person_id"] == actor.person_id:
        raise errors.Invalid("The owner already sees everything.")
    areas = _areas(data["areas"])
    expires = data.get("expires_at") or (now + dt.timedelta(days=GUEST_DAYS))
    if expires <= now:
        raise errors.Invalid("The access must end in the future.")
    grant = PolicyAccessGrant.objects.create(
        grantee_person_id=data["grantee_person_id"],
        granted_by=actor.person_id,
        expires_at=expires,
        created_by=audit.actor_id,
    )
    for policy, area, level in areas:
        PolicyAccessGrantArea.objects.create(grant=grant, policy=policy, area=area, access=level)
    record_audit(
        audit,
        "grant",
        "insurance_grant",
        grant.id,
        after={
            "grantee": str(grant.grantee_person_id),
            "areas": len(areas),
            "expires": expires.isoformat(),
        },
    )
    return grant  # type: ignore[no-any-return]


@transaction.atomic
def update(
    actor: Actor, audit: AuditActor, grant_id: uuid.UUID, data: dict[str, Any], now: dt.datetime
) -> PolicyAccessGrant:
    access.require_owner(actor)
    grant = PolicyAccessGrant.objects.filter(id=grant_id).first()
    if grant is None:
        raise errors.NotFound("No such grant.")
    if status_of(grant, now) == "revoked":
        raise errors.Conflict("A revoked grant cannot be changed. Create a new one.")
    if "expires_at" in data and data["expires_at"] is not None:
        grant.expires_at = data["expires_at"]
        grant.save(update_fields=["expires_at"])
    if "areas" in data:
        areas = _areas(data["areas"])
        PolicyAccessGrantArea.objects.filter(grant=grant).delete()
        for policy, area, level in areas:
            PolicyAccessGrantArea.objects.create(
                grant=grant, policy=policy, area=area, access=level
            )
    record_audit(
        audit,
        "change_grant",
        "insurance_grant",
        grant.id,
        after=grant_json(grant, now) | {"expires_at": str(grant.expires_at)},
    )
    return grant  # type: ignore[no-any-return]


@transaction.atomic
def revoke(
    actor: Actor, audit: AuditActor, grant_id: uuid.UUID, now: dt.datetime
) -> PolicyAccessGrant:
    access.require_owner(actor)
    grant = PolicyAccessGrant.objects.filter(id=grant_id).first()
    if grant is None:
        raise errors.NotFound("No such grant.")
    if grant.status == "revoked":
        raise errors.Conflict("This grant is already revoked.")
    grant.status, grant.revoked_at, grant.revoked_by = "revoked", now, actor.person_id
    grant.save(update_fields=["status", "revoked_at", "revoked_by"])
    record_audit(audit, "revoke_grant", "insurance_grant", grant.id)
    return grant  # type: ignore[no-any-return]


def list_grants(actor: Actor, now: dt.datetime) -> list[dict[str, Any]]:
    access.require_owner(actor)
    return [grant_json(g, now) for g in PolicyAccessGrant.objects.order_by("-created_at")]


def my_access(actor: Actor, audit: AuditActor, now: dt.datetime) -> list[dict[str, Any]]:
    """What the caller can see and do, listed by policy. Grant-limited views are audited."""
    out = []
    for policy_id, vis in access.visibility_map(actor).items():
        out.append(
            {
                "policy_id": str(policy_id),
                "areas": [{"area": a, "access": lvl} for a, lvl in sorted(vis.areas.items())],
            }
        )
    if not actor.is_owner:
        record_audit(
            audit,
            "view_my_access",
            "insurance_grant",
            actor.person_id,
            after={"policies": len(out)},
        )
    return out

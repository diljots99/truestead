"""The access resolver's application half (research R15): the one place every query asks.

No endpoint filters on its own. Owner sees everything; a member sees the policies they propose,
pay for or are insured under; grants add exactly their areas until they expire or are revoked.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from pfm.common.clock import get_clock
from pfm.identity.application.membership import Actor, Membership
from pfm.insurance.application import errors
from pfm.insurance.domain import access as rules
from pfm.insurance.infrastructure.models import (
    Policy,
    PolicyAccessGrantArea,
    PolicyInsured,
    PremiumPayment,
    PremiumSchedule,
)


def _now() -> dt.datetime:
    return get_clock().now()


def _parties() -> dict[str, rules.PolicyParties]:
    """Proposer, payers and insured people of every policy, read in four queries."""
    policies: dict[str, list[Any]] = {
        str(p.id): [str(p.proposer_person_id), set(), set()] for p in Policy.objects.all()
    }
    for pid, person in PolicyInsured.objects.values_list("policy_id", "person_id"):
        policies[str(pid)][2].add(str(person))
    for pid, person in PremiumSchedule.objects.exclude(default_payer_person_id=None).values_list(
        "policy_id", "default_payer_person_id"
    ):
        policies[str(pid)][1].add(str(person))
    for pid, person in PremiumPayment.objects.filter(voided_at=None).values_list(
        "due__policy_id", "payer_person_id"
    ):
        policies[str(pid)][1].add(str(person))
    return {
        pid: rules.PolicyParties(pid, row[0], tuple(sorted(row[1])), tuple(sorted(row[2])))
        for pid, row in policies.items()
    }


def _grants(person_id: uuid.UUID) -> list[rules.GrantFact]:
    rows = PolicyAccessGrantArea.objects.filter(grant__grantee_person_id=person_id).select_related(
        "grant"
    )
    return [
        rules.GrantFact(
            str(r.grant.grantee_person_id),
            str(r.policy_id),
            r.area,
            r.access,
            r.grant.expires_at,
            r.grant.status == "revoked",
        )
        for r in rows
    ]


def visibility_map(actor: Actor) -> dict[uuid.UUID, rules.Visibility]:
    """Visible policies with their areas; hidden policies are absent."""
    now = _now()
    grants = [] if actor.is_owner else _grants(actor.person_id)
    out: dict[uuid.UUID, rules.Visibility] = {}
    for pid, parties in _parties().items():
        vis = rules.resolve(
            person_id=str(actor.person_id),
            is_owner=actor.is_owner,
            parties=parties,
            grants=grants,
            now=now,
            is_guest=actor.role == Membership.Role.GUEST,
        )
        if vis.visible:
            out[uuid.UUID(pid)] = vis
    return out


def visible_policies(actor: Actor, *, include_void: bool = False) -> list[Policy]:
    vis = visibility_map(actor)
    qs = Policy.objects.filter(id__in=list(vis))
    if not include_void:
        qs = qs.filter(void_reason=None)
    return list(qs.order_by("insurer_name", "id"))


def require(
    actor: Actor, policy_id: uuid.UUID, area: str = "details", *, write: bool = False
) -> tuple[Policy, rules.Visibility]:
    """The policy and what the caller may do with it, or a not-found (never leaks a hidden one)."""
    policy = Policy.objects.filter(id=policy_id).first()
    vis = visibility_map(actor).get(policy_id) if policy else None
    if policy is None or vis is None or (not vis.can("details") and not vis.can(area)):
        raise errors.NotFound("No such policy.")
    if not vis.can(area, write=write):
        raise errors.Forbidden(
            "You can change this only if the owner has given you write access to it."
            if vis.can(area)
            else "You do not have access to this part of the policy."
        )
    return policy, vis


def can_see_area(actor: Actor, policy_id: uuid.UUID, area: str) -> bool:
    vis = visibility_map(actor).get(policy_id)
    return bool(vis and vis.can(area))


def require_owner(actor: Actor) -> None:
    if not actor.is_owner:
        raise errors.Forbidden("Only the household owner can do this.")


def is_grantee_write(actor: Actor, vis: rules.Visibility, area: str) -> bool:
    """A non-owner writing through a read-write grant: their entries are marked Inferred."""
    return not actor.is_owner and vis.can(area, write=True)


def has_grant_area(actor: Actor, policy_id: uuid.UUID, area: str) -> bool:
    """True when an active grant gives this person the area on the policy."""
    now = _now()
    return any(
        g.policy_id == str(policy_id) and g.area == area and rules.active_grant(g, now)
        for g in _grants(actor.person_id)
    )

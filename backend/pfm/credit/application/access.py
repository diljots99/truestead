"""The one access rule for credit data (research R4): the member and the household owner, no grants.

Every endpoint, link target and public function asks here. Another member's data is reported as
not found, never as forbidden, so its existence is not revealed.
"""

from __future__ import annotations

import uuid

from pfm.credit.application import errors
from pfm.identity.application.membership import Actor, Membership, Person


def can_view_member(actor: Actor, member_id: uuid.UUID) -> bool:
    if actor.role == Membership.Role.GUEST:
        return False
    if actor.is_owner:
        return True
    return actor.person_id == member_id


def visible_member_ids(actor: Actor) -> set[uuid.UUID]:
    """Members whose credit data the actor may see."""
    if actor.role == Membership.Role.GUEST:
        return set()
    if actor.is_owner:
        return set(Person.objects.filter(in_household=True).values_list("id", flat=True))
    return {actor.person_id}


def require_member(actor: Actor, member_id: uuid.UUID) -> None:
    """Raise not-found unless the actor may see this member's credit data."""
    if not can_view_member(actor, member_id):
        raise errors.NotFound("No such report or member.")


def require_owner(actor: Actor) -> None:
    if not actor.is_owner:
        raise errors.Forbidden("Only the household owner can do this.")

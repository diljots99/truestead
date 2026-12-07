"""Object-level visibility (OQ-8): the owner sees every member's tax data; a member sees only
their own. Returns 404-or-403 style problems through errors.Forbidden."""

from __future__ import annotations

import uuid

from pfm.identity.application.membership import Actor
from pfm.tax.application import errors
from pfm.tax.application.ports import get_ports


def require_view(actor: Actor, person_id: uuid.UUID) -> None:
    if not get_ports().people.exists(person_id):
        raise errors.NotFound("That person is not in this household.")
    if actor.is_owner or actor.person_id == person_id:
        return
    raise errors.Forbidden("You can see only your own tax details; the owner can see everyone's.")


def require_owner(actor: Actor) -> None:
    if not actor.is_owner:
        raise errors.Forbidden("Only the household owner can do this.")


def visible_people(actor: Actor, people: list[uuid.UUID]) -> list[uuid.UUID]:
    return people if actor.is_owner else [p for p in people if p == actor.person_id]

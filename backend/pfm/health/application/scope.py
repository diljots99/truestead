"""Scope and basis through the dashboard's visibility rules (T016, research R11): a member sees
their own scope only; anything else is 403. Health never decides who may see what."""

from __future__ import annotations

import datetime as dt
import uuid

from pfm.health.application import errors
from pfm.health.application import ports as p
from pfm.identity.application import people
from pfm.identity.application.membership import Actor
from pfm.networth.application.context import build_context


def query(
    actor: Actor,
    scope: str | None,
    member_id: str | None,
    basis: str | None,
    as_of: dt.date | None = None,
) -> p.Query:
    if scope not in (None, "", "household", "member"):
        raise errors.BadScope("The scope is household or member.")
    requested: str | None = None
    if scope == "member":
        if not member_id:
            raise errors.BadScope("Give member_id when the scope is a member.")
        try:
            requested = str(uuid.UUID(member_id))
        except ValueError as exc:
            raise errors.BadScope("member_id must be an id.") from exc
    elif scope == "household":
        requested = "household"
    household = frozenset(
        x.id for x in people.list_people(include_inactive=False) if x.in_household
    )
    ctx = build_context(actor, requested, basis, as_of, household)
    return p.Query(
        ctx.person, ctx.basis, ctx.as_of, ctx.today, ctx.is_owner, ctx.actor_person, ctx.user_id
    )

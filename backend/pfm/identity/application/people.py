"""People service (F02 FR-010): the people who can hold or bear an account, or owe money.

A person need not use the platform. Only the owner changes people; nothing is ever deleted, a
person who is no longer relevant is made inactive (and only when nothing still depends on them).
"""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.identity.infrastructure.models import Membership, Person

# A check another module registers: given a person id, return a plain-language reason the person
# can't be made inactive (for example "holds 50% of HDFC Savings"), or None when it is fine.
DeactivationGuard = Callable[[uuid.UUID], str | None]
_guards: list[DeactivationGuard] = []


def register_deactivation_guard(guard: DeactivationGuard) -> None:
    _guards.append(guard)


def _require_owner(actor: Actor) -> None:
    if not actor.is_owner:
        raise NotVisible("Ask the household owner to manage people.")


def snapshot(person: Person) -> dict[str, Any]:
    return {
        "display_name": person.display_name,
        "relationship": person.relationship,
        "in_household": person.in_household,
        "active": person.active,
    }


def list_people(*, include_inactive: bool = True) -> list[Person]:
    qs = Person.objects.all()
    if not include_inactive:
        qs = qs.filter(active=True)
    return list(qs.order_by("display_name", "id"))


def platform_user_ids() -> set[uuid.UUID]:
    """People who have a sign-in (household members)."""
    return set(Membership.objects.filter(active=True).values_list("person_id", flat=True))


def get_person(person_id: uuid.UUID) -> Person:
    person: Person | None = Person.objects.filter(id=person_id).first()
    if person is None:
        raise NotVisible("No such person.")
    return person


@transaction.atomic
def create(
    actor: Actor,
    audit: AuditActor,
    *,
    display_name: str,
    relationship: str | None = None,
    in_household: bool = True,
) -> Person:
    _require_owner(actor)
    name = display_name.strip()
    if not name:
        raise Problem("Enter the person's name.")
    if Person.objects.filter(display_name__iexact=name, active=True).exists():
        raise Conflict(
            f"{name} is already in your list. Use that person, or add a distinguishing detail."
        )
    person: Person = Person.objects.create(
        display_name=name,
        kind=Person.Kind.OTHER,
        relationship=relationship,
        in_household=in_household,
    )
    record_audit(audit, "create", "person", person.id, after=snapshot(person))
    return person


@transaction.atomic
def update(
    actor: Actor, audit: AuditActor, person_id: uuid.UUID, changes: dict[str, Any]
) -> Person:
    _require_owner(actor)
    person = get_person(person_id)
    before = snapshot(person)
    if "display_name" in changes:
        name = str(changes["display_name"]).strip()
        if not name:
            raise Problem("Enter the person's name.")
        person.display_name = name
    for field in ("relationship", "in_household"):
        if field in changes:
            setattr(person, field, changes[field])
    deactivating = changes.get("active") is False and person.active
    if deactivating:
        for guard in _guards:
            reason = guard(person.id)
            if reason:
                raise Conflict(f"{person.display_name} can't be made inactive: {reason}.")
        person.active = False
    elif changes.get("active") is True:
        person.active = True
    person.save()
    action = "deactivate" if deactivating else "update"
    record_audit(audit, action, "person", person.id, before=before, after=snapshot(person))
    return person

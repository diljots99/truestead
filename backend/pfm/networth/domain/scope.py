"""Scope and basis resolution (data-model DashboardView.scope and DashboardView.basis).

The owner chooses household or any person; a member is forced to their own scope and may not ask
for the household (403 `not_visible`, decided server-side so the frontend can never widen it).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

BASES = ("responsibility", "legal")


class ScopeError(ValueError):
    """The requested scope or basis is not allowed. `code` and `status` go to the API problem."""

    code = "invalid_scope"
    status = 422


class NotVisibleScope(ScopeError):
    code = "not_visible"
    status = 403


@dataclass(frozen=True)
class Scope:
    person: uuid.UUID | None  # None: the whole household

    @property
    def key(self) -> str:
        return "household" if self.person is None else f"person:{self.person}"


def resolve(
    requested: str | None,
    basis: str | None,
    *,
    is_owner: bool,
    actor_person: uuid.UUID,
    household_people: frozenset[uuid.UUID] = frozenset(),
) -> tuple[Scope, str]:
    """`requested` is "household", a person id, or None (owner: household; member: themselves)."""
    chosen = basis or "responsibility"
    if chosen not in BASES:
        raise ScopeError("The basis is responsibility or legal.")
    if not is_owner:
        if requested in (None, "", str(actor_person)):
            return Scope(actor_person), chosen
        raise NotVisibleScope("You can see your own figures only.")
    if requested in (None, "", "household"):
        return Scope(None), chosen
    try:
        person = uuid.UUID(requested)
    except ValueError as exc:
        raise ScopeError("The scope is household or a person.") from exc
    if household_people and person not in household_people:
        raise ScopeError("That person is not in this household.")
    return Scope(person), chosen

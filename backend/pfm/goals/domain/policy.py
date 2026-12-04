"""GoalPolicy: who may see and change what (research R15, FR-001a). One testable place.

Reads that fail return NONE, which the application layer turns into 404 (existence not revealed).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from enum import StrEnum

from pfm.goals.domain.types import Scope


class Access(StrEnum):
    FULL = "full"
    OWN_ONLY = "own_only"  # an unshared household goal the member has contributed to
    NONE = "none"


@dataclass(frozen=True)
class Viewer:
    person_id: uuid.UUID
    is_owner: bool


@dataclass(frozen=True)
class GoalFacts:
    scope: Scope
    owner_person_id: uuid.UUID | None
    created_by_person_id: uuid.UUID
    shared: bool


def access(goal: GoalFacts, viewer: Viewer, has_contribution: bool = False) -> Access:
    """The owner sees everything; a member sees their own personal goals, goals they created, and
    shared household goals. An unshared household goal shows a contributing member only their own
    rows."""
    if viewer.is_owner:
        return Access.FULL
    if goal.scope is Scope.PERSONAL:
        return Access.FULL if goal.owner_person_id == viewer.person_id else Access.NONE
    if goal.shared or goal.created_by_person_id == viewer.person_id:
        return Access.FULL
    return Access.OWN_ONLY if has_contribution else Access.NONE


def can_create(scope: Scope, owner_person_id: uuid.UUID | None, viewer: Viewer) -> bool:
    if scope is Scope.HOUSEHOLD:
        return viewer.is_owner and owner_person_id is None
    return owner_person_id == viewer.person_id


def can_manage(goal: GoalFacts, viewer: Viewer) -> bool:
    """Edit, close, reprioritise: the owner, and a member on their own personal goal."""
    if viewer.is_owner:
        return True
    return goal.scope is Scope.PERSONAL and goal.owner_person_id == viewer.person_id


def can_set_shared(viewer: Viewer) -> bool:
    return viewer.is_owner


def can_contribute(
    goal: GoalFacts, viewer: Viewer, share_pct_positive: bool, has_contribution: bool = False
) -> bool:
    """Link or earmark an account or holding: only money the caller holds or bears. A personal goal
    accepts only its own member's money; a household goal accepts any member's own money when the
    member can see it or has contributed to it before."""
    if not share_pct_positive:
        return False
    if goal.scope is Scope.PERSONAL:
        return goal.owner_person_id == viewer.person_id
    if viewer.is_owner:
        return True
    return access(goal, viewer, has_contribution) is not Access.NONE

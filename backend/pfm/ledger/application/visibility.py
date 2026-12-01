"""AccountVisibility port and its F01 adapter (research R7, FR-040a to FR-040c).

The owner sees every account. A member sees only accounts linked to their Person in
LedgerAccountParty (F02 will maintain these links from holders and responsibility shares).
Lines on accounts the caller cannot see are redacted here, server-side, never by the frontend.
"""

from __future__ import annotations

import uuid
from typing import Protocol

from pfm.identity.application.membership import Actor
from pfm.ledger.infrastructure import repositories

REDACTED_LABEL = "another household account"


class AccountVisibility(Protocol):
    def visible_ids(self, actor: Actor) -> set[uuid.UUID] | None:
        """None means every account is visible."""
        ...


class PartyLinkVisibility:
    def visible_ids(self, actor: Actor) -> set[uuid.UUID] | None:
        if actor.is_owner:
            return None
        return repositories.account_ids_for_person(actor.person_id)


_visibility: AccountVisibility = PartyLinkVisibility()


def get_visibility() -> AccountVisibility:
    return _visibility


def can_see(actor: Actor, account_id: uuid.UUID) -> bool:
    visible = _visibility.visible_ids(actor)
    return visible is None or account_id in visible


def can_use(actor: Actor, account_id: uuid.UUID, is_system: bool) -> bool:
    """Members may record against system accounts (household income and expenses, opening
    equity, transfer in transit): they are bookkeeping accounts, not anyone's money."""
    return is_system or can_see(actor, account_id)


def can_see_entry(actor: Actor, account_ids: set[uuid.UUID]) -> bool:
    """An entry is visible if the caller can see at least one of its accounts."""
    visible = _visibility.visible_ids(actor)
    return visible is None or bool(account_ids & visible)

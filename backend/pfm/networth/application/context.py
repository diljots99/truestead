"""The request context shared by every dashboard service, and the consistent-read helper."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal

from django.db import connection, transaction

from pfm.common.clock import household_today
from pfm.common.money import Money
from pfm.identity.application.membership import Actor, current_tenant
from pfm.networth.application import errors
from pfm.networth.domain import scope as scoping


@dataclass(frozen=True)
class ViewContext:
    scope: scoping.Scope
    basis: str
    as_of: dt.date
    today: dt.date
    is_owner: bool
    actor_person: uuid.UUID
    user_id: int

    @property
    def person(self) -> uuid.UUID | None:
        return self.scope.person

    @property
    def acting_person(self) -> uuid.UUID | None:
        """Who contributors filter visibility for: nobody for the owner, the member otherwise."""
        return None if self.is_owner else self.actor_person

    @property
    def is_past(self) -> bool:
        return self.as_of < self.today

    def key(self, prefix: str) -> str:
        return f"{prefix}:{self.scope.key}:{self.basis}"


def today() -> dt.date:
    return household_today(current_tenant().time_zone)


def build_context(
    actor: Actor,
    scope: str | None,
    basis: str | None,
    as_of: dt.date | None = None,
    household_people: frozenset[uuid.UUID] = frozenset(),
) -> ViewContext:
    now = today()
    if as_of is not None and as_of > now:
        raise errors.FutureAsOf("Pick today or an earlier date.")
    try:
        chosen, chosen_basis = scoping.resolve(
            scope,
            basis,
            is_owner=actor.is_owner,
            actor_person=actor.person_id,
            household_people=household_people,
        )
    except scoping.NotVisibleScope as exc:
        raise errors.ScopeNotAllowed(str(exc)) from exc
    except scoping.ScopeError as exc:
        raise errors.Problem(str(exc)) from exc
    return ViewContext(
        chosen, chosen_basis, as_of or now, now, actor.is_owner, actor.person_id, actor.user_id
    )


@contextmanager
def read_transaction() -> Iterator[None]:
    """One consistent snapshot for a whole request (research R18).

    A fresh transaction is read-only at REPEATABLE READ, so a posting that lands while contributors
    are being read is not seen by the later ones. Inside an outer transaction (tests, callers that
    already hold one) it is a savepoint and the outer isolation applies.
    """
    outer = connection.in_atomic_block
    with transaction.atomic():
        if not outer:
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        yield


def money(amount: Decimal | None) -> dict[str, str] | None:
    return (
        None if amount is None else {"amount": Money(amount, "INR").as_string(), "currency": "INR"}
    )


def money_required(amount: Decimal) -> dict[str, str]:
    return {"amount": Money(amount, "INR").as_string(), "currency": "INR"}

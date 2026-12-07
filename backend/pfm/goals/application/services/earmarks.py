# mypy: disable-error-code="no-any-return"
"""Earmarks: part of an account's balance set aside for a goal. They move no money (FR-003).

An earmark is an append-only history of amounts. Nothing here touches the ledger.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from django.db import transaction

from pfm.goals.application import audit as audit_log
from pfm.goals.application import ports as p
from pfm.goals.application.context import Caller, today
from pfm.goals.application.errors import AlreadyLinked, GoalNotFound, NotAllowed, Problem
from pfm.goals.application.services import figures, sources
from pfm.goals.application.services import goals as goal_service
from pfm.goals.domain import policy
from pfm.goals.domain.types import ZERO
from pfm.goals.infrastructure import models as m


def _amount(raw: Any) -> Decimal:
    try:
        value = Decimal(str(raw))
    except (InvalidOperation, ValueError) as exc:
        raise Problem("The amount must be a number like 100000.00.") from exc
    if not value.is_finite() or value < 0:
        raise Problem("The amount can't be negative.")
    return value


def _append(
    earmark: m.Earmark, amount: Decimal, reason: str, day: dt.date, actor: str, note: str | None
) -> m.EarmarkChange:
    previous = figures.current_amounts([earmark.id]).get(earmark.id, ZERO)
    return m.EarmarkChange.objects.create(
        earmark=earmark,
        effective_on=day,
        amount_after=amount,
        delta=amount - previous,
        reason=reason,
        note=note,
        created_by=actor,
    )


def release(earmark: m.Earmark, actor: Any, day: dt.date, note: str | None = None) -> None:
    """End an earmark with a final change of zero (reason released), audited."""
    previous = figures.current_amounts([earmark.id]).get(earmark.id, ZERO)
    _append(earmark, ZERO, "released", day, str(actor.actor_id), note)
    earmark.ended_on = day
    earmark.save()
    audit_log.audit(
        actor,
        "earmark_release",
        "goal_earmark",
        earmark.id,
        before={"amount": f"{previous:f}"},
        after={"amount": "0.00"},
    )


@transaction.atomic
def set_earmark(
    caller: Caller, goal_id: uuid.UUID, account_id: uuid.UUID, amount_raw: Any, note: str | None
) -> m.Earmark:
    """Create an earmark for the caller on an account, or change theirs if one is live."""
    goal = goal_service.get_goal(caller, goal_id)
    goal_service.require_open(goal)
    amount = _amount(amount_raw)
    day = today()
    sources.lock_source(account_id)
    sources.check_contribution_right(caller, goal, "account", account_id)
    if m.GoalSource.objects.filter(
        source_kind="account", source_id=account_id, ended_on__isnull=True
    ).exists():
        raise AlreadyLinked(
            "That whole account already backs a goal, so part of it can't also be earmarked."
        )
    live = m.Earmark.objects.filter(
        goal=goal, account_id=account_id, member_person_id=caller.person_id, ended_on__isnull=True
    ).first()
    if amount == ZERO:
        if live is None:
            raise Problem("There is no earmark to release.", code="no_earmark")
        release(live, caller.audit, day, note)
        return live
    sources.check_tier(goal, "account", account_id, day)
    _check_cap(caller.person_id, account_id, amount, day)
    if live is None:
        live = m.Earmark.objects.create(
            goal=goal,
            account_id=account_id,
            member_person_id=caller.person_id,
            created_on=day,
            created_by=caller.actor_label,
        )
        _append(live, amount, "set", day, caller.actor_label, note)
        audit_log.audit(
            caller.audit,
            "earmark_create",
            "goal_earmark",
            live.id,
            after={"goal_id": str(goal.id), "account_id": str(account_id), "amount": f"{amount:f}"},
        )
        return live
    return _change(caller, live, amount, day, note)


def _check_cap(person: uuid.UUID, account_id: uuid.UUID, amount: Decimal, day: dt.date) -> None:
    found = p.current().accounts.values([account_id], day, "responsibility")
    if isinstance(found, p.Unavailable) or found.get(account_id) is None:
        raise Problem("We can't read that account's balance right now, so it can't be earmarked.")
    value = found[account_id]
    if value.value_inr is None:
        raise Problem(
            "That account's balance is Unknown, so an amount can't be earmarked from it yet.",
            code="balance_unknown",
        )
    cover = value.shares.get(person, ZERO)
    if amount > cover:
        raise Problem(
            f"You can earmark at most your share of the balance, ₹{cover:,.2f}.",
            code="over_share",
        )


def _change(
    caller: Caller, earmark: m.Earmark, amount: Decimal, day: dt.date, note: str | None
) -> m.Earmark:
    previous = figures.current_amounts([earmark.id]).get(earmark.id, ZERO)
    if amount == previous:
        raise Problem("That is already the earmarked amount.", code="no_change")
    reason = "increase" if amount > previous else "decrease"
    _append(earmark, amount, reason, day, caller.actor_label, note)
    audit_log.audit(
        caller.audit,
        f"earmark_{reason}",
        "goal_earmark",
        earmark.id,
        before={"amount": f"{previous:f}"},
        after={"amount": f"{amount:f}"},
    )
    return earmark


@transaction.atomic
def change_earmark(
    caller: Caller, goal_id: uuid.UUID, earmark_id: uuid.UUID, amount_raw: Any, note: str | None
) -> m.Earmark:
    goal = goal_service.get_goal(caller, goal_id, allow_own_only=True)
    goal_service.require_open(goal)
    earmark = m.Earmark.objects.filter(id=earmark_id, goal=goal, ended_on__isnull=True).first()
    if earmark is None:
        raise GoalNotFound("We couldn't find that earmark.")
    manageable = policy.can_manage(goal_service.facts_of(goal), caller.viewer)
    if earmark.member_person_id != caller.person_id and not manageable:
        raise NotAllowed("You can only change your own earmarks.")
    amount = _amount(amount_raw)
    day = today()
    if amount == ZERO:
        release(earmark, caller.audit, day, note)
        return earmark
    _check_cap(earmark.member_person_id, earmark.account_id, amount, day)
    return _change(caller, earmark, amount, day, note)


def history(caller: Caller, goal_id: uuid.UUID) -> list[m.EarmarkChange]:
    goal = goal_service.get_goal(caller, goal_id, allow_own_only=True)
    qs = m.EarmarkChange.objects.filter(earmark__goal=goal)
    if goal_service.access_of(caller, goal) is policy.Access.OWN_ONLY or (
        not caller.is_owner and goal.scope == "household"
    ):
        qs = qs.filter(earmark__member_person_id=caller.person_id)
    return list(qs.order_by("effective_on", "created_at", "id"))

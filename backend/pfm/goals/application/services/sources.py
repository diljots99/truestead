# mypy: disable-error-code="no-any-return"
"""Linking whole accounts and holdings to goals, and ending those links (US1, R4, FR-002).

At most one active full link per source (a database fact, with an advisory lock closing the race),
an account with a full link cannot carry earmarks (OQ-2), and an emergency fund accepts only
money that is available now or accessible with notice (FR-008).
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db import IntegrityError, connection, transaction

from pfm.goals.application import audit as audit_log
from pfm.goals.application import ports as p
from pfm.goals.application.context import Caller, today
from pfm.goals.application.errors import (
    AlreadyLinked,
    GoalNotFound,
    IneligibleSource,
    NotAllowed,
    NotYourMoney,
    Problem,
)
from pfm.goals.application.services import goals as goal_service
from pfm.goals.domain import policy
from pfm.goals.domain.types import ELIGIBLE_TIERS, ZERO, GoalType, Scope, Tier
from pfm.goals.infrastructure import models as m

TIER_WORDS = {
    Tier.LOCKED: "It is locked (for example pledged or a retirement scheme)",
    Tier.NONE: "It can't be turned into cash quickly",
}


def lock_source(source_id: uuid.UUID) -> None:
    """Serialise link and earmark writes on one account or holding (research R4)."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 1))", [str(source_id)])


def person_share(kind: str, source_id: uuid.UUID, person: uuid.UUID, day: dt.date) -> Decimal:
    ports = p.current()
    port = ports.accounts if kind == "account" else ports.holdings
    return port.share_of(person, source_id, day)


def check_tier(goal: m.Goal, kind: str, source_id: uuid.UUID, day: dt.date) -> None:
    """An emergency fund refuses money that is locked or pledged (FR-008)."""
    if goal.type != GoalType.EMERGENCY_FUND:
        return
    found = p.current().tiers.tiers([(kind, source_id)], day)
    if isinstance(found, p.Unavailable):
        raise IneligibleSource(
            "We can't tell yet how quickly this money can be reached, so it can't back an "
            "emergency fund."
        )
    tier = found.get((kind, source_id), Tier.NONE)
    if tier not in ELIGIBLE_TIERS:
        raise IneligibleSource(
            f"{TIER_WORDS.get(tier, TIER_WORDS[Tier.NONE])}, so it can't back an emergency fund. "
            "Money that is available now or accessible with notice can."
        )


def check_contribution_right(caller: Caller, goal: m.Goal, kind: str, source_id: uuid.UUID) -> None:
    day = today()
    share = person_share(kind, source_id, caller.person_id, day)
    contributed = goal_service.has_contribution(goal.id, caller.person_id)
    allowed = policy.can_contribute(
        goal_service.facts_of(goal), caller.viewer, share > ZERO, contributed
    )
    if not allowed:
        if goal.scope == Scope.PERSONAL.value and goal.owner_person_id != caller.person_id:
            raise GoalNotFound("We couldn't find that goal.")
        raise NotYourMoney("You can only use money from accounts and holdings you hold or bear.")


@transaction.atomic
def link(caller: Caller, goal_id: uuid.UUID, kind: str, source_id: uuid.UUID) -> m.GoalSource:
    goal = goal_service.get_goal(caller, goal_id)
    goal_service.require_open(goal)
    if kind not in ("account", "holding"):
        raise Problem("Link an account or a holding.")
    lock_source(source_id)
    check_contribution_right(caller, goal, kind, source_id)
    day = today()
    existing = m.GoalSource.objects.filter(
        source_kind=kind, source_id=source_id, ended_on__isnull=True
    ).first()
    if existing is not None:
        raise AlreadyLinked(
            "That money already backs a goal. A whole account or holding backs one goal; "
            "to share an account between goals, earmark an amount of it instead."
            if kind == "account"
            else "That holding already backs a goal. A holding backs one goal."
        )
    if (
        kind == "account"
        and m.Earmark.objects.filter(account_id=source_id, ended_on__isnull=True).exists()
    ):
        raise AlreadyLinked(
            "Part of that account is already earmarked for a goal, so it can't be linked whole. "
            "Release the earmarks first, or earmark an amount instead."
        )
    check_tier(goal, kind, source_id, day)
    try:
        with transaction.atomic():
            source = m.GoalSource.objects.create(
                goal=goal,
                source_kind=kind,
                source_id=source_id,
                linked_by=caller.person_id,
                linked_on=day,
                created_by=caller.actor_label,
            )
    except IntegrityError as exc:  # a concurrent link won the race
        raise AlreadyLinked("That money already backs a goal.") from exc
    audit_log.audit(
        caller.audit,
        "link",
        "goal_source",
        source.id,
        after={"goal_id": str(goal.id), "kind": kind, "source_id": str(source_id)},
    )
    return source


def end_source(
    source: m.GoalSource, reason: str, actor: Any, day: dt.date, action: str = "unlink"
) -> None:
    source.ended_on = day
    source.end_reason = reason
    source.save()
    audit_log.audit(
        actor,
        action,
        "goal_source",
        source.id,
        before={"ended_on": None},
        after={"ended_on": day.isoformat(), "end_reason": reason},
    )


@transaction.atomic
def unlink(caller: Caller, goal_id: uuid.UUID, source_id: uuid.UUID) -> m.GoalSource:
    goal = goal_service.get_goal(caller, goal_id, allow_own_only=True)
    source = m.GoalSource.objects.filter(id=source_id, goal=goal, ended_on__isnull=True).first()
    if source is None:
        raise GoalNotFound("We couldn't find that link.")
    manageable = policy.can_manage(goal_service.facts_of(goal), caller.viewer)
    if not manageable and source.linked_by != caller.person_id:
        raise NotAllowed("You can only unlink money you linked yourself.")
    goal_service.require_open(goal)
    end_source(source, "unlinked", caller.audit, today())
    return source


def list_sources(caller: Caller, goal_id: uuid.UUID) -> list[m.GoalSource]:
    goal = goal_service.get_goal(caller, goal_id)
    return list(m.GoalSource.objects.filter(goal=goal).order_by("linked_on", "id"))


def _prompt(goal_id: uuid.UUID, source: m.GoalSource, kind: str, day: dt.date) -> None:
    m.GoalSourcePrompt.objects.create(
        goal_id=goal_id, ended_source=source, kind=kind, created_on=day
    )


def end_for_closed_account(account_id: uuid.UUID, day: dt.date) -> int:
    """An account closed: end its sources and earmarks, keep their history, ask the owner."""
    n = 0
    for source in m.GoalSource.objects.filter(
        source_kind="account", source_id=account_id, ended_on__isnull=True
    ).select_related("goal"):
        end_source(source, "account_closed", audit_log.SYSTEM, day, "automatic_end")
        _prompt(source.goal_id, source, "account_closed", day)
        n += 1
    from pfm.goals.application.services import earmarks

    for earmark in m.Earmark.objects.filter(account_id=account_id, ended_on__isnull=True):
        earmarks.release(earmark, audit_log.SYSTEM, day, "The account was closed.")
        n += 1
    return n


def end_for_sold_holding(holding_id: uuid.UUID, day: dt.date) -> int:
    n = 0
    for source in m.GoalSource.objects.filter(
        source_kind="holding", source_id=holding_id, ended_on__isnull=True
    ):
        end_source(source, "holding_sold", audit_log.SYSTEM, day, "automatic_end")
        _prompt(source.goal_id, source, "holding_sold", day)
        n += 1
    return n


def prompts(caller: Caller, include_resolved: bool = False) -> list[m.GoalSourcePrompt]:
    visible = {g.id for g in goal_service.visible_goals(caller, ["active", "achieved"])}
    qs = m.GoalSourcePrompt.objects.filter(goal_id__in=visible)
    if not include_resolved:
        qs = qs.filter(resolved_on__isnull=True)
    return list(qs.select_related("ended_source").order_by("created_on", "id"))


@transaction.atomic
def resolve_prompt(caller: Caller, prompt_id: uuid.UUID, resolution: str) -> m.GoalSourcePrompt:
    if resolution not in ("linked_account", "earmarked", "dismissed"):
        raise Problem("Say how this was settled: linked an account, earmarked, or dismissed.")
    prompt = m.GoalSourcePrompt.objects.filter(id=prompt_id).first()
    if prompt is None:
        raise GoalNotFound("We couldn't find that question.")
    goal = goal_service.get_goal(caller, prompt.goal_id)
    if not policy.can_manage(goal_service.facts_of(goal), caller.viewer):
        raise NotAllowed("Only the owner of the goal can settle this.")
    if prompt.resolved_on is not None:
        raise Problem("That question was already settled.", code="already_resolved")
    prompt.resolved_on = today()
    prompt.resolution = resolution
    prompt.save()
    audit_log.audit(
        caller.audit,
        "prompt_resolve",
        "goal_source_prompt",
        prompt.id,
        after={"resolution": resolution},
    )
    return prompt


def reconcile(goal: m.Goal, day: dt.date) -> None:
    """End sources the provider says are gone; flag emergency-fund sources that left the tiers."""
    ports = p.current()
    live = list(m.GoalSource.objects.filter(goal=goal, ended_on__isnull=True))
    for kind, port in (("account", ports.accounts), ("holding", ports.holdings)):
        ids = [s.source_id for s in live if s.source_kind == kind]
        if not ids:
            continue
        values = port.values(ids, day, "responsibility")
        if isinstance(values, p.Unavailable):
            continue
        for source in (s for s in live if s.source_kind == kind):
            v = values.get(source.source_id)
            if v is not None and v.state in ("closed", "sold"):
                reason = "account_closed" if kind == "account" else "holding_sold"
                end_source(source, reason, audit_log.SYSTEM, day, "automatic_end")
                _prompt(goal.id, source, reason, day)
    if goal.type == GoalType.EMERGENCY_FUND:
        _flag_ineligible(goal, day)


def _flag_ineligible(goal: m.Goal, day: dt.date) -> None:
    live = list(m.GoalSource.objects.filter(goal=goal, ended_on__isnull=True))
    if not live:
        return
    found = p.current().tiers.tiers([(s.source_kind, s.source_id) for s in live], day)
    if isinstance(found, p.Unavailable):
        return
    for source in live:
        tier = found.get((source.source_kind, source.source_id), Tier.NONE)
        eligible = tier in ELIGIBLE_TIERS
        if not eligible and source.ineligible_since is None:
            source.ineligible_since = day
            source.save()
            audit_log.audit(
                audit_log.SYSTEM,
                "eligibility_change",
                "goal_source",
                source.id,
                after={"ineligible_since": day.isoformat()},
            )
            owners = [goal.owner_person_id or goal.created_by_person_id]
            p.current().notifier.notify(owners, "source_ineligible", goal.id, goal.name)
        elif eligible and source.ineligible_since is not None:
            source.ineligible_since = None
            source.save()
            audit_log.audit(
                audit_log.SYSTEM,
                "eligibility_change",
                "goal_source",
                source.id,
                after={"ineligible_since": None},
            )

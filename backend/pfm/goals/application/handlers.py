"""Reaction handlers registered on the dispatcher. They only enqueue or end-date; the rules live
in the services (Principle VII)."""

from __future__ import annotations

import uuid
from typing import Any

from django.db import transaction

from pfm.accounts.application.events import AccountClosed
from pfm.goals.application.events import HoldingSold
from pfm.goals.application.services import assumptions, sources
from pfm.goals.infrastructure import models as m
from pfm.goals.infrastructure import tasks
from pfm.ledger.application.events import EntriesPosted

__all__ = ["AccountClosed", "HoldingSold"]


def affected_goal_ids() -> list[uuid.UUID]:
    """Active goals backed by an account: any of them may have reached its target."""
    ids = set(
        m.GoalSource.objects.filter(
            ended_on__isnull=True, source_kind="account", goal__status="active"
        ).values_list("goal_id", flat=True)
    )
    ids |= set(
        m.Earmark.objects.filter(ended_on__isnull=True, goal__status="active").values_list(
            "goal_id", flat=True
        )
    )
    return sorted(ids, key=str)


def enqueue(tenant_id: uuid.UUID, goal_ids: list[uuid.UUID]) -> None:
    for goal_id in goal_ids:
        transaction.on_commit(
            lambda g=goal_id: tasks.evaluate_goal.delay(str(tenant_id), str(g))  # type: ignore[misc]
        )


def on_entries_posted(event: EntriesPosted) -> None:
    enqueue(event.tenant_id, affected_goal_ids())


def on_entries_posted_batch(batch: list[EntriesPosted]) -> None:
    """One evaluation per affected goal for a whole bulk posting, not one per entry."""
    enqueue(batch[0].tenant_id, affected_goal_ids())


def on_account_closed(event: AccountClosed) -> None:
    sources.end_for_closed_account(event.account_id, event.close_date)


def on_holding_sold(event: HoldingSold) -> None:
    sources.end_for_sold_holding(event.holding_id, event.sold_on)


def on_household_created(*args: Any, **kwargs: Any) -> None:
    """Seed the default rates and settings for a new household (T016)."""
    assumptions.ensure_defaults()

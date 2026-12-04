"""Events goals publishes and consumes. Handlers only enqueue work; no rules live in them."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class GoalAchieved:
    tenant_id: uuid.UUID
    goal_id: uuid.UUID
    achieved_on: dt.date


@dataclass(frozen=True)
class GoalClosed:
    tenant_id: uuid.UUID
    goal_id: uuid.UUID
    kind: str  # spent | abandoned
    closed_on: dt.date


@dataclass(frozen=True)
class HoldingSold:
    """Consumed from investments (F06). Until that module publishes it, the nightly sweep notices
    a sold holding through the holdings port instead."""

    tenant_id: uuid.UUID
    holding_id: uuid.UUID
    sold_on: dt.date

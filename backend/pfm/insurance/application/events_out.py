"""Module-level domain events, published after the surrounding transaction commits (T099)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from django.db import transaction

from pfm.common import events


@dataclass(frozen=True)
class PolicyStatusChanged:
    policy_id: uuid.UUID
    status: str


@dataclass(frozen=True)
class PremiumMatched:
    policy_id: uuid.UUID
    due_id: uuid.UUID
    payment_id: uuid.UUID


@dataclass(frozen=True)
class PolicyClosed:
    policy_id: uuid.UUID
    kind: str


@dataclass(frozen=True)
class ClaimSettled:
    claim_id: uuid.UUID
    policy_id: uuid.UUID


def publish_after_commit(event: object) -> None:
    transaction.on_commit(lambda: events.publish(event))

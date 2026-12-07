"""Domain events the optimizer publishes (ids only, no amounts: Principle X)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class PrepaymentPlanCreated:
    tenant_id: uuid.UUID
    plan_id: uuid.UUID


@dataclass(frozen=True)
class PrepaymentPlanClosed:
    tenant_id: uuid.UUID
    plan_id: uuid.UUID
    status: str  # completed | abandoned

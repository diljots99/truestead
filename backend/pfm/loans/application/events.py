"""Domain-event payloads F05 publishes (ports.md). They carry the loan id, its kind and a date:
never a loan number and never an amount, so nothing sensitive reaches a reminder (Principle X)."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class LoanOverdue:
    tenant_id: uuid.UUID
    loan_id: uuid.UUID
    kind: str
    occurrence_date: dt.date


@dataclass(frozen=True)
class LoanAlertRaised:
    tenant_id: uuid.UUID
    loan_id: uuid.UUID
    alert_kind: str  # ltv_warning | ltv_limit | target_date | commitment_behind
    on: dt.date


@dataclass(frozen=True)
class LoanReminder:
    tenant_id: uuid.UUID
    loan_id: uuid.UUID
    reminder_kind: str  # interest_due | commitment
    due_date: dt.date
    lead_days: int


@dataclass(frozen=True)
class GoldRatePublished:
    """Published by F06 when it has a new gold rate; F05 re-checks its gold loans."""

    tenant_id: uuid.UUID
    rate_date: dt.date
    purity_rates: tuple[tuple[int, str], ...] = ()  # (karat, rate per gram as text)

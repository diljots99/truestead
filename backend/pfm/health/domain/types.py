"""Domain types for the health score. No floats anywhere; an unknown is a value, never a zero."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum


class Key(StrEnum):
    SAVINGS = "savings"
    DEBT = "debt"
    LIQUIDITY = "liquidity"
    INVESTMENTS = "investments"
    CREDIT_UTILISATION = "credit_utilisation"
    INSURANCE_COVER = "insurance_cover"
    CREDIT_SCORE = "credit_score"
    GOAL_PROGRESS = "goal_progress"


MAIN_KEYS = (Key.SAVINGS, Key.DEBT, Key.LIQUIDITY, Key.INVESTMENTS)
ALL_KEYS = tuple(Key)
LOWER_IS_BETTER = frozenset({Key.DEBT, Key.CREDIT_UTILISATION})


class Reason(StrEnum):
    NO_INCOME = "no_income"
    NO_ASSETS = "no_assets"
    NO_INVESTMENT_VALUATIONS = "no_investment_valuations"
    LOAN_EMI_UNKNOWN = "loan_emi_unknown"
    NO_TARGETS_SET = "no_targets_set"
    NO_CREDIT_REPORT = "no_credit_report"
    NO_ACTIVE_GOALS = "no_active_goals"
    PROVIDER_NOT_AVAILABLE = "provider_not_available"


@dataclass(frozen=True)
class Unknown:
    """A figure that cannot be given. Carries why, so the screen can say it in plain words."""

    reason: Reason


@dataclass(frozen=True)
class BandPoint:
    threshold: Decimal
    score: Decimal


@dataclass(frozen=True)
class Settings:
    version_no: int
    effective_from: dt.datetime
    origin: str
    note: str | None
    weights: dict[Key, Decimal]
    bands: dict[Key, tuple[BandPoint, ...]]


@dataclass(frozen=True)
class Input:
    """One input figure behind a component (FR-006)."""

    key: str
    label: str
    value: Decimal | None
    unit: str  # inr | ratio | months | points | count
    fact_status: str = "Derived"
    source_module: str = ""
    drill_down: str | None = None
    as_of: dt.date | None = None
    held_by_other: bool = False


@dataclass(frozen=True)
class StaleAccount:
    account_id: str
    name: str
    last_reconciled: dt.date | None


@dataclass(frozen=True)
class Outcome:
    """What the metric stage produced for a component, before bands and weights."""

    key: Key
    metric: Decimal | None
    unit: str
    unknown: Reason | None = None
    inputs: tuple[Input, ...] = ()
    notes: tuple[str, ...] = ()
    window: tuple[dt.date, dt.date] | None = None
    stale: tuple[StaleAccount, ...] = ()
    gap_basis: dict[str, Decimal] = field(default_factory=dict)


@dataclass(frozen=True)
class Scored:
    key: Key
    status: str  # known | unknown | not_weighted
    outcome: Outcome
    weight: Decimal
    score: Decimal | None = None
    effective_weight: Decimal | None = None
    contribution: Decimal | None = None


@dataclass(frozen=True)
class Total:
    status: str  # complete | partial | none
    known_weight: Decimal
    score: Decimal | None
    score_display: int | None
    components: tuple[Scored, ...]

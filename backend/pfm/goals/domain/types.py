"""Value types and month arithmetic shared by the goals domain (pure Python, no Django).

Money and rates are `Decimal` only. A figure that cannot be known is `None` (Unknown), never zero.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from enum import StrEnum

ZERO = Decimal(0)
ONE = Decimal(1)
PAISA = Decimal("0.01")
HORIZON_MONTHS = 600


class GoalType(StrEnum):
    EMERGENCY_FUND = "emergency_fund"
    WEDDING = "wedding"
    VACATION = "vacation"
    HOME_DOWN_PAYMENT = "home_down_payment"
    VEHICLE = "vehicle"
    EDUCATION = "education"
    CUSTOM = "custom"


class Scope(StrEnum):
    HOUSEHOLD = "household"
    PERSONAL = "personal"


class TargetKind(StrEnum):
    FIXED = "fixed"
    INFLATION_ADJUSTED = "inflation_adjusted"
    EMERGENCY_COMPUTED = "emergency_computed"


class GoalStatus(StrEnum):
    ACTIVE = "active"
    ACHIEVED = "achieved"
    SPENT = "spent"
    ABANDONED = "abandoned"


class Tier(StrEnum):
    AVAILABLE_NOW = "available_now"
    ACCESSIBLE_WITH_NOTICE = "accessible_with_notice"
    LOCKED = "locked"
    NONE = "none"


ELIGIBLE_TIERS = frozenset({Tier.AVAILABLE_NOW, Tier.ACCESSIBLE_WITH_NOTICE})

ASSET_TYPES = (
    "equity",
    "hybrid",
    "debt",
    "gold_silver",
    "retirement",
    "crypto",
    "cash_savings",
)

DEFAULT_RATES: dict[str, Decimal] = {
    "equity": Decimal("0.100000"),
    "hybrid": Decimal("0.085000"),
    "debt": Decimal("0.070000"),
    "gold_silver": Decimal("0.060000"),
    "retirement": Decimal("0.000000"),
    "crypto": Decimal("0.000000"),
    "cash_savings": Decimal("0.000000"),
}


@dataclass(frozen=True)
class Assumption:
    """One stated assumption of an estimate (kind, subject, value, where it came from)."""

    kind: str
    subject: str
    value: str
    source: str


def round_paisa(value: Decimal) -> Decimal:
    """Round half-up to the paisa, at a named boundary."""
    return value.quantize(PAISA, rounding=ROUND_HALF_UP)


def ceil_paisa(value: Decimal) -> Decimal:
    """Round up to the next paisa so a required amount always reaches the target."""
    return value.quantize(PAISA, rounding=ROUND_CEILING)


def month_index(day: dt.date) -> int:
    return day.year * 12 + day.month - 1


def month_start(index: int) -> dt.date:
    return dt.date(index // 12, index % 12 + 1, 1)


def add_months(day: dt.date, months: int) -> dt.date:
    """The first day of the month `months` after the month of `day`."""
    return month_start(month_index(day) + months)


def months_between(start: dt.date, end: dt.date) -> int:
    """Whole calendar months from the month of `start` to the month of `end` (can be negative)."""
    return month_index(end) - month_index(start)


def month_key(day: dt.date) -> str:
    return f"{day.year:04d}-{day.month:02d}"


def last_completed_months(today: dt.date, count: int) -> list[str]:
    """The last `count` completed calendar months before `today`'s month, oldest first."""
    current = month_index(today)
    return [month_key(month_start(current - n)) for n in range(count, 0, -1)]

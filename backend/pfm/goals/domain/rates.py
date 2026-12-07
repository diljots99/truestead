"""The growth-rate resolver (research R7, OQ-8). Returns the rate and where it came from.

Order: the goal's own override, the contractual rate (an FD or RD until maturity), the account's
recorded rate, the declared scheme rate, the household default, and last "rate unknown" (0%).
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum

from pfm.goals.domain.types import ZERO


class Origin(StrEnum):
    GOAL_OVERRIDE = "goal_override"
    CONTRACTUAL = "contractual"
    ACCOUNT_RATE = "account_rate"
    DECLARED = "declared"
    HOUSEHOLD_DEFAULT = "household_default"
    RATE_UNKNOWN = "rate_unknown"


@dataclass(frozen=True)
class SourceRates:
    """What is known about one source's growth. Missing pieces are None."""

    asset_type: str
    contractual_rate: Decimal | None = None
    maturity_date: dt.date | None = None
    account_rate: Decimal | None = None
    declared_rate: Decimal | None = None


@dataclass(frozen=True)
class Resolved:
    rate: Decimal
    origin: Origin
    # after a deposit matures the money grows at this rate (the cash and savings default)
    after_maturity_rate: Decimal | None = None
    matures_on: dt.date | None = None


def resolve(
    rates: SourceRates,
    defaults: dict[str, Decimal],
    overrides: dict[str, Decimal],
    as_of: dt.date,
) -> Resolved:
    cash = defaults.get("cash_savings", ZERO)
    if rates.asset_type in overrides:
        return Resolved(overrides[rates.asset_type], Origin.GOAL_OVERRIDE)
    if rates.contractual_rate is not None:
        live = rates.maturity_date is None or rates.maturity_date > as_of
        if live:
            return Resolved(rates.contractual_rate, Origin.CONTRACTUAL, cash, rates.maturity_date)
        return Resolved(cash, Origin.HOUSEHOLD_DEFAULT)
    if rates.account_rate is not None:
        return Resolved(rates.account_rate, Origin.ACCOUNT_RATE)
    if rates.declared_rate is not None:
        return Resolved(rates.declared_rate, Origin.DECLARED)
    if rates.asset_type == "retirement":
        return Resolved(ZERO, Origin.RATE_UNKNOWN)
    if rates.asset_type in defaults:
        return Resolved(defaults[rates.asset_type], Origin.HOUSEHOLD_DEFAULT)
    return Resolved(ZERO, Origin.RATE_UNKNOWN)

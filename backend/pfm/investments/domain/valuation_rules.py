"""A valuation rule per holding kind (research R12): what each kind is valued from.

`SOURCE_BY_KIND` says which input the kind needs; the helpers compute the derived values for the
kinds that have no market price. Every rule returns a `Valuation` with its status and a note that
says which rule was used, so the screen can show it.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from pfm.investments.domain.valuation import (
    DERIVED,
    INFERRED,
    UNVALUED,
    VERIFIED,
    Valuation,
    money2,
)

# kind -> the input its value comes from
SOURCE_BY_KIND = {
    "mutual_fund": "price",
    "stock": "price",
    "etf": "price",
    "reit_invit": "price",
    "bond": "price_or_accrual",
    "foreign_stock_etf": "price",
    "crypto": "price",
    "nps": "price",
    "sgb": "price_or_gold",
    "digital_metal": "stated_or_gold",
    "physical_metal": "metal",
    "epf": "stated",
    "ppf": "stated",
    "p2p": "stated",
    "post_office": "accrual",
    "unlisted_share": "owner",
    "other_manual": "owner",
}


def bond_value(
    face_value: Decimal,
    units: Decimal,
    coupon_pct: Decimal,
    last_coupon: dt.date,
    as_of: dt.date,
) -> Valuation:
    """Not traded: face value plus interest accrued since the last coupon (simple, actual/365)."""
    days = max((as_of - last_coupon).days, 0)
    accrued = face_value * units * coupon_pct / Decimal(100) * Decimal(days) / Decimal(365)
    return Valuation(
        money2(face_value * units + accrued),
        DERIVED,
        "face value plus accrued interest",
        as_of,
        note=f"Face value plus {days} days of accrued interest.",
    )


@dataclass(frozen=True)
class RateStep:
    from_date: dt.date
    rate_pct: Decimal


def post_office_value(
    principal: Decimal,
    start: dt.date,
    as_of: dt.date,
    rates: list[RateStep],
    compounding: str,
    rule_version: str,
) -> Valuation:
    """Principal plus contractual interest: the scheme's rate on the day it was bought, compounded
    yearly (`annual`) or not at all (`simple`), part years pro rata."""
    applicable = [r for r in rates if r.from_date <= start]
    if not applicable or as_of < start:
        return UNVALUED
    rate = max(applicable, key=lambda r: r.from_date).rate_pct / Decimal(100)
    days = (as_of - start).days
    full_years, rest = divmod(days, 365)
    if compounding == "annual":
        value = principal * (1 + rate) ** full_years
        value += value * rate * Decimal(rest) / Decimal(365)
    else:
        value = principal + principal * rate * Decimal(days) / Decimal(365)
    return Valuation(
        money2(value),
        DERIVED,
        "post-office scheme rule",
        as_of,
        note=f"Principal plus contractual interest by rule {rule_version}.",
    )


def p2p_value(
    outstanding_principal: Decimal | None, defaults: Decimal, as_of: dt.date
) -> Valuation:
    """Outstanding principal from the platform's statement, less defaults."""
    if outstanding_principal is None:
        return UNVALUED
    return Valuation(
        money2(max(outstanding_principal - defaults, Decimal(0))),
        VERIFIED,
        "platform statement",
        as_of,
        note="Outstanding principal less defaults.",
    )


def at_cost(cost: Decimal | None, as_of: dt.date) -> Valuation:
    """No owner valuation: shown at cost and labelled so, never as a market value."""
    if cost is None:
        return UNVALUED
    return Valuation(money2(cost), INFERRED, "at cost", as_of, note="Shown at cost.")

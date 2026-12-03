"""Foreign holdings: native cost and price, INR through dated rates, price/currency split (R13).

For one lot bought at rate r0 (INR per unit) and valued at r1:
  INR gain = native_value * r1 - native_cost * r0
  price effect    = (native_value - native_cost) * r0     (the move in the asset at the old rate)
  currency effect = native_value * (r1 - r0)               (the rupee move on today's value)
The two add up to the INR gain exactly. An unknown rate gives Unknown, never a guess.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from pfm.investments.domain.lots import money4


@dataclass(frozen=True)
class FxSplit:
    cost_inr: Decimal
    value_inr: Decimal
    gain_inr: Decimal
    price_effect_inr: Decimal
    currency_effect_inr: Decimal


def split_gain(
    native_cost: Decimal,
    native_value: Decimal,
    rate_at_purchase: Decimal | None,
    rate_at_valuation: Decimal | None,
) -> FxSplit | None:
    if rate_at_purchase is None or rate_at_valuation is None:
        return None
    cost = money4(native_cost * rate_at_purchase)
    value = money4(native_value * rate_at_valuation)
    price = money4((native_value - native_cost) * rate_at_purchase)
    gain = value - cost
    return FxSplit(cost, value, gain, price, gain - price)  # currency effect closes the gap


def is_foreign(currency: str, exchange: str | None, home: str = "INR") -> bool:
    """A foreign asset: a non-rupee instrument listed outside India (FR-013a)."""
    return currency != home and (exchange or "").upper() not in {"NSE", "BSE"}

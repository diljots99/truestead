"""Cash-flow classification for returns (data-model.md "Cash-flow classification", research R8).

Investor view: an outflow is money leaving the owner's other funds into the holding, an inflow is
money coming back. Internal events (bonus, split, merger, a switch, a transfer between own holdings,
interest that stays inside an EPF/PPF/NPS balance) are not external flows.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

OUTFLOW_TYPES = frozenset(
    {"purchase", "sip_instalment", "rights", "contribution_employee", "contribution_employer"}
)
INFLOW_TYPES = frozenset(
    {
        "redemption",
        "sale",
        "maturity",
        "call",
        "withdrawal",
        "p2p_repayment",
        "dividend_payout",
        "coupon",
        "distribution_interest",
        "distribution_dividend",
        "distribution_capital_repayment",
    }
)
INTERNAL_TYPES = frozenset(
    {
        "interest_credit",
        "bonus",
        "split",
        "merger",
        "switch_in",
        "switch_out",
        "crypto_transfer_in",
        "crypto_transfer_out",
        "p2p_default",
        "p2p_write_off",
        "reversal",
    }
)


@dataclass(frozen=True)
class CashFlow:
    on: dt.date
    amount: Decimal  # negative = outflow, positive = inflow


def classify(type_: str, paid_out: bool = False) -> int:
    """-1 outflow, +1 inflow, 0 internal. `paid_out` makes an interest credit an inflow."""
    if type_ in OUTFLOW_TYPES:
        return -1
    if type_ in INFLOW_TYPES:
        return 1
    if type_ == "interest_credit" and paid_out:
        return 1
    if type_ in INTERNAL_TYPES:
        return 0
    raise ValueError(f"Unknown transaction type {type_!r}")


def flows_for(
    type_: str, on: dt.date, amount: Decimal, *, paid_out: bool = False
) -> list[CashFlow]:
    """The external cash flows one transaction makes. A reinvested dividend is an inflow and an
    outflow on the same day, which nets to zero."""
    if type_ == "dividend_reinvest":
        return [CashFlow(on, amount), CashFlow(on, -amount)]
    sign = classify(type_, paid_out)
    return [CashFlow(on, sign * amount)] if sign else []

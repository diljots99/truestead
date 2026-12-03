"""Real adapters for F05's ports; the application falls back to null adapters when absent."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pfm.loans.application import ports


class CardsEmiSource:
    """F19's real card EMI plans, read-only (research R23)."""

    def list(self, as_of: dt.date) -> list[ports.CardEmiPlan]:
        from pfm.accounts.application import card_port
        from pfm.cards.application import public

        out = []
        for plan in public.list_emi_plans("active"):
            card = card_port.system_card(plan.account_id)
            out.append(
                ports.CardEmiPlan(
                    plan.plan_id,
                    card.nickname if card else "Card",
                    None,
                    Decimal(plan.remaining_principal),
                    plan.instalment_amount,
                    plan.instalments_remaining,
                    None,
                    plan.state,
                )
            )
        return out


def install() -> None:
    ports.install(cards=CardsEmiSource())

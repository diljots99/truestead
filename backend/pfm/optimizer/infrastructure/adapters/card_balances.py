"""CardBalances port over F19's public card EMI plans. Revolving balances are not exposed by the
cards module yet, so only EMI plans are listed (the screen says so)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pfm.cards.application import public as cards_public
from pfm.identity.application.membership import Actor
from pfm.optimizer.application.ports import LoanBookResult
from pfm.optimizer.domain.model import ONE, LoanState

HUNDRED = Decimal(100)


class CardBalances:
    def loans(self, actor: Actor, as_of: dt.date) -> LoanBookResult:
        notes = [
            "Revolving card balances are not available yet, so only card EMI plans are listed."
        ]
        if not actor.is_owner:
            return LoanBookResult([], notes)
        out: list[LoanState] = []
        for plan in cards_public.list_emi_plans("active"):
            label = "Card EMI"
            if (
                plan.annual_rate is None
                or plan.instalment_amount is None
                or not plan.instalments_remaining
                or plan.remaining_principal <= 0
            ):
                notes.append(
                    f"{label}: the rate or instalments are not recorded, so it is left out."
                )
                continue
            state = {
                "outstanding": str(plan.remaining_principal),
                "as_of": as_of.isoformat(),
                "terms": [
                    {
                        "effective_from": as_of.isoformat(),
                        "annual_rate": str(plan.annual_rate),
                        "emi": str(plan.instalment_amount),
                        "tenure_months": None,
                    }
                ],
                "emi_day": as_of.day,
                "method": "monthly_reducing",
                "emi_up": False,
                "charge_rule": {},
                "paid_this_year": "0",
            }
            out.append(
                LoanState(
                    loan_id=str(plan.plan_id),
                    kind="card_emi",
                    label=label,
                    outstanding_principal=plan.remaining_principal,
                    nominal_rate=plan.annual_rate / HUNDRED,
                    emi=plan.instalment_amount,
                    remaining_months=plan.instalments_remaining,
                    simulator_state=state,
                    responsibility_share=ONE,
                    data_status="current" if plan.remaining_fact_status == "verified" else "stale",
                    last_reconciled_on=as_of if plan.remaining_fact_status == "verified" else None,
                )
            )
        return LoanBookResult(out, notes)


__all__ = ["CardBalances"]

"""What is owed on a card: billed, unbilled, EMI principal not yet billed (R4, R10)."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal

from pfm.accounts.application.card_port import CardAccount
from pfm.cards.application import bills, emi, emi_posting
from pfm.cards.infrastructure.models import CardProfile, EmiPlan
from pfm.ledger.application import accounts_port

ZERO = Decimal(0)


@dataclass(frozen=True)
class Owed:
    billed: Decimal
    unbilled: Decimal
    emi_unbilled: Decimal
    total: Decimal
    emi_derived: bool  # part of the EMI figure comes from plan memo, not the ledger


def _memo_principal(profile: CardProfile, as_of: dt.date) -> Decimal:
    """Remaining principal of open plans the ledger does not hold (no conversion credit)."""
    total = ZERO
    for plan in EmiPlan.objects.filter(
        profile=profile, conversion_posted=False, start_date__lte=as_of
    ):
        billed = sum(
            (
                i.principal_part
                for i in plan.instalments.filter(statement__statement_date__lte=as_of)
            ),
            ZERO,
        )
        total += (
            max(plan.principal - billed, ZERO) if plan.state != EmiPlan.State.COMPLETED else ZERO
        )
    return total


def owed_as_of(profile: CardProfile, card: CardAccount, as_of: dt.date) -> Owed:
    card_balance = accounts_port.balances([card.ledger_account_id], as_of)[
        card.ledger_account_id
    ].amount
    ledger_emi = emi_posting.emi_balance(profile, as_of)
    memo = _memo_principal(profile, as_of)
    open_billed = sum(
        (Decimal(b["remaining"]["amount"]) for b in bills.open_bills(profile, card, as_of)), ZERO
    )
    billed = min(open_billed, max(card_balance, ZERO))
    emi_total = ledger_emi + memo
    return Owed(billed, card_balance - billed, emi_total, card_balance + emi_total, memo > ZERO)


def owed_json(owed: Owed, currency: str) -> dict[str, object]:
    return {
        "billed": bills.money(owed.billed, currency),
        "unbilled": bills.money(owed.unbilled, currency),
        "emi_unbilled": bills.money(owed.emi_unbilled, currency),
        "total": bills.money(owed.total, currency),
        "emi_derived": owed.emi_derived,
    }


__all__ = ["Owed", "emi", "owed_as_of", "owed_json"]

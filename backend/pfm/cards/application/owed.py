"""What is owed on a card: billed, unbilled, EMI principal not yet billed (R4, R10)."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from pfm.accounts.application.card_port import CardAccount
from pfm.cards.application import bills, emi, fmt
from pfm.cards.application import payments as payments_reader
from pfm.cards.application.statements import current_statements
from pfm.cards.domain import bill_status
from pfm.cards.infrastructure.models import CardProfile, EmiInstalment, EmiPlan
from pfm.ledger.application import accounts_port

ZERO = Decimal(0)


@dataclass(frozen=True)
class Owed:
    billed: Decimal
    unbilled: Decimal
    emi_unbilled: Decimal
    total: Decimal
    emi_derived: bool  # part of the EMI figure comes from plan memo, not the ledger


def _memo_principal(
    plans: list[EmiPlan],
    billed_by_plan: dict[uuid.UUID, list[tuple[dt.date, Decimal]]],
    as_of: dt.date,
) -> Decimal:
    """Remaining principal of open plans the ledger does not hold (no conversion credit)."""
    total = ZERO
    for plan in plans:
        if plan.start_date > as_of:
            continue
        billed = sum((p for when, p in billed_by_plan.get(plan.id, []) if when <= as_of), ZERO)
        total += (
            max(plan.principal - billed, ZERO) if plan.state != EmiPlan.State.COMPLETED else ZERO
        )
    return total


def owed_as_of(profile: CardProfile, card: CardAccount, as_of: dt.date) -> Owed:
    return owed_series(profile, card, [as_of])[as_of]


def owed_series(
    profile: CardProfile, card: CardAccount, days: Sequence[dt.date]
) -> dict[dt.date, Owed]:
    """What is owed on the card at the end of each of `days`.

    Everything that does not depend on the day (statements, payments, EMI plans, the balance
    history) is read once, so a trend of 36 statements costs the queries of one reading, not 36.
    """
    days = sorted(set(days))
    card_balance = accounts_port.balance_series(card.ledger_account_id, days)
    emi_ledger = (
        accounts_port.balance_series(profile.emi_ledger_account_id, days)
        if profile.emi_ledger_account_id is not None
        else None
    )
    plans = list(EmiPlan.objects.filter(profile=profile, conversion_posted=False))
    billed_by_plan: dict[uuid.UUID, list[tuple[dt.date, Decimal]]] = {}
    for plan_id, when, principal in EmiInstalment.objects.filter(
        plan__in=[p.id for p in plans]
    ).values_list("plan_id", "statement__statement_date", "principal_part"):
        billed_by_plan.setdefault(plan_id, []).append((when, principal))
    known = bills.known_bills(current_statements(profile))
    payments = payments_reader.read(profile, card).payments
    result: dict[dt.date, Owed] = {}
    for day in days:
        balance = card_balance[day].amount
        ledger_emi = emi_ledger[day].amount if emi_ledger is not None else ZERO
        memo = _memo_principal(plans, billed_by_plan, day)
        results, _, _ = bill_status.evaluate(known, payments, day)
        open_billed = sum(
            (Decimal(fmt.amount(r.remaining)) for r in results if r.status in bills.OPEN_STATUSES),
            ZERO,
        )
        billed = min(open_billed, max(balance, ZERO))
        emi_total = ledger_emi + memo
        result[day] = Owed(billed, balance - billed, emi_total, balance + emi_total, memo > ZERO)
    return result


def owed_json(owed: Owed, currency: str) -> dict[str, object]:
    return {
        "billed": bills.money(owed.billed, currency),
        "unbilled": bills.money(owed.unbilled, currency),
        "emi_unbilled": bills.money(owed.emi_unbilled, currency),
        "total": bills.money(owed.total, currency),
        "emi_derived": owed.emi_derived,
    }


__all__ = ["Owed", "emi", "owed_as_of", "owed_json", "owed_series"]

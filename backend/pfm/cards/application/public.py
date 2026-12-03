"""The ports other modules use (module-ports.md): F03 intake, F05 EMI plans, F10 and F11 dues."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal

from pfm.accounts.application import card_port
from pfm.cards.application import bills, classification, cycle, emi
from pfm.cards.application.dto import ChargeTypeSuggestion
from pfm.cards.application.statements import check_summary, record_statement
from pfm.cards.domain import emi as emi_rules
from pfm.cards.infrastructure.models import CardProfile, EmiPlan
from pfm.ledger.application import accounts_port

__all__ = [
    "BillDueDTO",
    "EmiPlanDTO",
    "ExpectedDueDTO",
    "check_summary",
    "classify_lines",
    "expected_dues",
    "list_emi_plans",
    "record_statement",
    "upcoming_dues",
]


@dataclass(frozen=True)
class BillDueDTO:
    """No card number beyond the last 4 and no merchant data (Principle X)."""

    account_id: uuid.UUID
    card_name: str
    last4: str | None
    statement_id: uuid.UUID
    due_date: dt.date
    total_due: Decimal
    minimum_due: Decimal
    applied: Decimal
    remaining: Decimal
    status: str


@dataclass(frozen=True)
class ExpectedDueDTO:
    account_id: uuid.UUID
    card_name: str
    last4: str | None
    statement_date: dt.date
    due_date: dt.date
    fact_status: str = "inferred"


@dataclass(frozen=True)
class EmiPlanDTO:
    plan_id: uuid.UUID
    account_id: uuid.UUID
    source: str
    state: str
    principal: Decimal
    remaining_principal: Decimal
    remaining_fact_status: str
    annual_rate: Decimal | None
    tenure_months: int | None
    instalment_amount: Decimal | None
    instalments_remaining: int | None


def _cards() -> list[tuple[CardProfile, card_port.CardAccount]]:
    out = []
    for profile in CardProfile.objects.all():
        card = card_port.system_card(profile.account_id)
        if card is not None and card.state not in ("closed", "replaced"):
            out.append((profile, card))
    return out


def upcoming_dues(as_of: dt.date, horizon_days: int) -> list[BillDueDTO]:
    """Open bills whose due date is on or before the horizon (overdue ones included)."""
    end = as_of + dt.timedelta(days=horizon_days)
    dues: list[BillDueDTO] = []
    for profile, card in _cards():
        for bill in bills.open_bills(profile, card, as_of):
            due = dt.date.fromisoformat(bill["due_date"])
            if due <= end:
                dues.append(
                    BillDueDTO(
                        card.id,
                        card.nickname,
                        card.last4,
                        uuid.UUID(bill["statement_id"]),
                        due,
                        Decimal(bill["total_due"]["amount"]),
                        Decimal(bill["minimum_due"]["amount"]),
                        Decimal(bill["applied"]["amount"]),
                        Decimal(bill["remaining"]["amount"]),
                        bill["status"],
                    )
                )
    return sorted(dues, key=lambda d: (d.due_date, d.card_name))


def expected_dues(as_of: dt.date, horizon_days: int) -> list[ExpectedDueDTO]:
    """Dues the cycle predicts before the statement arrives, always marked inferred."""
    end = as_of + dt.timedelta(days=horizon_days)
    out: list[ExpectedDueDTO] = []
    for profile, card in _cards():
        nxt = cycle.expected(profile, as_of)
        if nxt is None:
            continue
        due = dt.date.fromisoformat(str(nxt["due_date"]))
        if due <= end:
            out.append(
                ExpectedDueDTO(
                    card.id,
                    card.nickname,
                    card.last4,
                    dt.date.fromisoformat(str(nxt["statement_date"])),
                    due,
                )
            )
    return sorted(out, key=lambda d: d.due_date)


def list_emi_plans(state: str | None = None) -> list[EmiPlanDTO]:
    """Card EMI plans for loan lists and projections (read-only)."""
    plans = EmiPlan.objects.select_related("profile")
    if state is not None:
        plans = plans.filter(state=state)
    result = []
    for plan in plans.order_by("start_date"):
        left, status = emi.remaining(plan)
        result.append(
            EmiPlanDTO(
                plan.id,
                plan.profile.account_id,
                "card",
                plan.state,
                plan.principal,
                left,
                status,
                plan.annual_rate,
                plan.tenure_months,
                plan.instalment_amount,
                emi_rules.instalments_remaining(plan.tenure_months, plan.instalments.count()),
            )
        )
    return result


def classify_lines(account_id: uuid.UUID, entry_ids: list[uuid.UUID]) -> list[ChargeTypeSuggestion]:
    """Charge type per posted line by rule. Pure: nothing is stored."""
    card = card_port.system_card(account_id)
    if card is None:
        return []
    return classification.suggest(
        accounts_port.entry_lines_on_account(card.ledger_account_id, entry_ids)
    )

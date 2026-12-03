"""Ledger side of EMI plans (R4): the per-card EMI principal account and the two templates.

Conversion (the issuer showed a credit): D card / C EMI principal. Billed instalment principal:
D EMI principal / C card. Neither is income or expense, so a purchase counts once.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from pfm.accounts.application.card_port import CardAccount
from pfm.audit.application.services import AuditActor
from pfm.cards.infrastructure.models import CardProfile, EmiPlan
from pfm.common.ids import uuid7
from pfm.common.money import Money
from pfm.ledger.application import accounts_port
from pfm.ledger.application.posting import PostingContext


def ensure_emi_account(profile: CardProfile, card: CardAccount) -> uuid.UUID:
    """Create the card's "EMI principal not yet billed" account on the first plan."""
    if profile.emi_ledger_account_id is not None:
        return profile.emi_ledger_account_id
    account = accounts_port.create_child_liability(
        name=f"{card.nickname}: EMI principal not yet billed",
        parent_ledger_id=card.ledger_account_id,
        external_ref=uuid7(),
    )
    profile.emi_ledger_account_id = account.id
    profile.save(update_fields=["emi_ledger_account_id"])
    return account.id


def _ctx(audit: AuditActor, reason: str) -> PostingContext:
    return accounts_port.derived_context(audit, reason)


def post_conversion(
    audit: AuditActor, profile: CardProfile, card: CardAccount, plan: EmiPlan, on: dt.date
) -> uuid.UUID:
    emi_account = ensure_emi_account(profile, card)
    return accounts_port.post_emi_move(
        "emi_conversion",
        on=on,
        amount=Money(plan.principal, card.currency),
        card_ledger_id=card.ledger_account_id,
        emi_ledger_id=emi_account,
        description=f"EMI conversion on {card.nickname}",
        ctx=_ctx(audit, "emi_conversion"),
    )


def post_instalment_principal(
    audit: AuditActor,
    profile: CardProfile,
    card: CardAccount,
    amount: Decimal,
    on: dt.date,
    sequence: int,
) -> uuid.UUID:
    emi_account = ensure_emi_account(profile, card)
    return accounts_port.post_emi_move(
        "emi_instalment",
        on=on,
        amount=Money(amount, card.currency),
        card_ledger_id=card.ledger_account_id,
        emi_ledger_id=emi_account,
        description=f"EMI instalment {sequence} principal on {card.nickname}",
        ctx=_ctx(audit, "emi_instalment"),
    )


def emi_balance(profile: CardProfile, as_of: dt.date | None = None) -> Decimal:
    """Principal not yet billed in the ledger (zero when the card has no EMI account)."""
    if profile.emi_ledger_account_id is None:
        return Decimal(0)
    return accounts_port.balances([profile.emi_ledger_account_id], as_of)[
        profile.emi_ledger_account_id
    ].amount

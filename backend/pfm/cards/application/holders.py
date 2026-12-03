"""Who holds a card and who made which spend (FR-024, FR-025). Read-mostly."""

from __future__ import annotations

import uuid
from collections import defaultdict
from decimal import Decimal
from typing import Any

from pfm.accounts.application import card_port
from pfm.cards.application.bills import money
from pfm.cards.application.errors import OwnerOnly
from pfm.cards.application.statements import current_day
from pfm.cards.infrastructure.models import AddOnCard, CardLineHolder, CardProfile
from pfm.identity.application.membership import Actor
from pfm.ledger.application import accounts_port

ZERO = Decimal(0)


def holder_of(entry_id: uuid.UUID) -> CardLineHolder | None:
    return CardLineHolder.objects.filter(entry_id=entry_id).order_by("-created_at", "-id").first()


def require_line_rights(
    actor: Actor, profile: CardProfile, card: card_port.CardAccount, entry_id: uuid.UUID
) -> None:
    """The owner may change any line; an add-on holder only the lines attributed to them."""
    if actor.is_owner:
        return
    attributed = holder_of(entry_id)
    if attributed is None or attributed.person_id != actor.person_id:
        raise OwnerOnly("You can only change lines that are yours. Ask the household owner.")


def card_holders_json(actor: Actor, account_id: uuid.UUID) -> dict[str, Any]:
    card = card_port.get_card(actor, account_id)
    day = current_day()
    return {
        "account_id": str(account_id),
        "holders": [
            {
                "person_id": str(h.person_id),
                "name": card_port.person_name(h.person_id),
                "legal_pct": str(h.legal_pct),
                "responsibility_pct": str(h.responsibility_pct),
            }
            for h in card_port.holders(card.id, day)
        ],
    }


def spends_by_holder(profile: CardProfile, card: card_port.CardAccount) -> list[dict[str, Any]]:
    """Charges on the card per holder (an add-on holder or the primary)."""
    totals: dict[uuid.UUID | None, Decimal] = defaultdict(lambda: ZERO)
    for line in accounts_port.lines_in_range(card.ledger_account_id, None, None):
        if line.side != "C":
            continue
        attributed = holder_of(line.entry_id)
        totals[attributed.person_id if attributed else None] += line.amount.amount
    return [
        {
            "person_id": str(person) if person else None,
            "name": card_port.person_name(person) if person else "Primary holder",
            "spent": money(amount, card.currency),
        }
        for person, amount in totals.items()
    ]


def payments_by_payer(profile: CardProfile, card: card_port.CardAccount) -> list[dict[str, Any]]:
    """Confirmed payments on the card per payer: the account that paid, or an outside payer."""
    from pfm.cards.application import payments as payments_reader

    read = payments_reader.read(profile, card)
    confirmed = [p for p in read.payments if p.confirmed]
    sources = card_port.source_account_names([p.id for p in confirmed])
    totals: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for payment in confirmed:
        outside = read.outside.get(payment.id)
        if outside is not None:
            person = outside.payer_person_id
            assert outside.payer_name or person  # a database constraint: one of the two is set
            payer = outside.payer_name or card_port.person_name(person)  # type: ignore[arg-type]
        else:
            payer = sources.get(payment.id, "Unknown")
        totals[payer] += payment.amount
    return [
        {"payer": payer, "paid": money(amount, card.currency)} for payer, amount in totals.items()
    ]


def add_on_holder_ids(profile: CardProfile) -> list[uuid.UUID]:
    return [a.holder_person_id for a in AddOnCard.objects.filter(profile=profile, active=True)]

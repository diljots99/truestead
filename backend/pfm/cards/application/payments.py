"""Payments on a card, read from the ledger and F02's transfer links (R5, R6).

A payment is a debit on the card account in a transfer. It is confirmed when F02 has linked both
sides (or both sides sit in one entry), unconfirmed while one side waits in Transfer in transit.
Credits that are not transfers (refunds, reversals) are "credits received", never payments.
"""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal

from pfm.accounts.application.card_port import CardAccount
from pfm.cards.domain.bill_status import Payment
from pfm.cards.infrastructure.models import CardOutsidePayment, CardProfile
from pfm.ledger.application import accounts_port


@dataclass(frozen=True)
class CardPayments:
    payments: list[Payment]
    credits_received: list[tuple[uuid.UUID, dt.date, Decimal]]
    outside: dict[uuid.UUID, CardOutsidePayment]


def read(
    profile: CardProfile,
    card: CardAccount,
    force_unconfirmed: frozenset[uuid.UUID] = frozenset(),
    force_confirmed: frozenset[uuid.UUID] = frozenset(),
) -> CardPayments:
    outside = {o.entry_id: o for o in CardOutsidePayment.objects.filter(profile=profile)}
    payments: list[Payment] = []
    credits: list[tuple[uuid.UUID, dt.date, Decimal]] = []
    for line in accounts_port.debit_lines(card.ledger_account_id):
        if profile.emi_ledger_account_id in line.other_ledger_ids:
            continue  # an EMI move between the card and its EMI account is not a payment
        if line.entry_id in outside:
            confirmed = outside[line.entry_id].confirmed
        elif line.linked:
            confirmed = True  # F02 linked both sides of this transfer
        elif line.entry_kind == "transfer":
            confirmed = not line.in_transit  # one side waiting in transit is not yet confirmed
        else:
            credits.append((line.entry_id, line.entry_date, line.amount.amount))
            continue
        if line.entry_id in force_unconfirmed:
            confirmed = False
        if line.entry_id in force_confirmed:
            confirmed = True
        payments.append(Payment(line.entry_id, line.entry_date, line.amount.amount, confirmed))
    return CardPayments(payments, credits, outside)

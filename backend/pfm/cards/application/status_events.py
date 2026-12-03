"""Publish CardBillStatusChanged when a transfer is linked or unlinked (T047)."""

from __future__ import annotations

from pfm.accounts.application.card_port import system_card
from pfm.accounts.application.events import TransferLinked, TransferUnlinked
from pfm.cards.application import bills
from pfm.cards.application import events as card_events
from pfm.cards.application.statements import current_day
from pfm.cards.infrastructure.models import CardProfile
from pfm.common import events


def on_transfer_changed(event: TransferLinked | TransferUnlinked) -> None:
    entries = frozenset(event.entry_ids)
    linked = isinstance(event, TransferLinked)
    today = current_day()
    for account_id in event.account_ids:
        card = system_card(account_id)
        profile = CardProfile.objects.filter(account_id=account_id).first()
        if card is None or profile is None:
            continue
        before = bills.statuses(
            profile,
            card,
            today,
            force_unconfirmed=entries if linked else frozenset(),
            force_confirmed=frozenset() if linked else entries,
        )
        after = bills.statuses(profile, card, today)
        for statement_id, new in after.items():
            old = before.get(statement_id, new)
            if old != new:
                events.publish(
                    card_events.CardBillStatusChanged(
                        event.tenant_id, account_id, statement_id, old, new
                    )
                )

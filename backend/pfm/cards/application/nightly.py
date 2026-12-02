"""Nightly re-evaluation of bills as of today (T106): a bill can become overdue with no new data.
Nothing is stored; a change from yesterday's reading is published so F10 can remind."""

from __future__ import annotations

import datetime as dt

from pfm.accounts.application.card_port import system_card
from pfm.cards.application import bills
from pfm.cards.application import events as card_events
from pfm.cards.application.statements import current_day
from pfm.cards.infrastructure.models import CardProfile
from pfm.common import events
from pfm.identity.application.membership import current_tenant


def refresh_statuses(today: dt.date | None = None) -> int:
    """Publish CardBillStatusChanged for every bill whose status differs from yesterday's."""
    today = today or current_day()
    changed = 0
    for profile in CardProfile.objects.all():
        card = system_card(profile.account_id)
        if card is None or card.state in ("closed", "replaced"):
            continue
        before = bills.statuses(profile, card, today - dt.timedelta(days=1))
        for statement_id, new in bills.statuses(profile, card, today).items():
            old = before.get(statement_id, new)
            if old != new:
                changed += 1
                events.publish(
                    card_events.CardBillStatusChanged(
                        current_tenant().id, card.id, statement_id, old, new
                    )
                )
    return changed

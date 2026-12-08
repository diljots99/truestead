"""Composition root: connects goals to the dispatcher and to household creation."""

from __future__ import annotations


def register() -> None:
    from pfm.common import events
    from pfm.goals.application import handlers
    from pfm.identity.application.membership import on_household_created
    from pfm.ledger.application.events import EntriesPosted

    events.register(
        EntriesPosted, handlers.on_entries_posted, batch=handlers.on_entries_posted_batch
    )
    events.register(handlers.AccountClosed, handlers.on_account_closed)
    events.register(handlers.HoldingSold, handlers.on_holding_sold)
    on_household_created(handlers.on_household_created)

"""Composition root for cards: subscribe to the events of other modules and register ports."""

from __future__ import annotations


def connect() -> None:
    from pfm.accounts.application.events import (
        AccountRegistered,
        CardLimitEdited,
        TransferLinked,
        TransferUnlinked,
    )
    from pfm.cards.application import close_blocker, ingestion_hook, registration, status_events
    from pfm.common import close_blockers, events

    events.register(AccountRegistered, registration.on_account_registered)
    events.register(CardLimitEdited, registration.on_limit_edited)
    events.register(TransferLinked, status_events.on_transfer_changed)
    events.register(TransferUnlinked, status_events.on_transfer_changed)
    close_blockers.register(close_blocker.blocking_reasons)
    ingestion_hook.register()

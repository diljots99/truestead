"""Composition root for assets: subscribe to ledger events and register vault link targets."""

from __future__ import annotations


def connect() -> None:
    from pfm.assets.application import link_targets, suggestions
    from pfm.common import events
    from pfm.ledger.application.events import CategoryTagged, EntriesPosted

    events.register(
        EntriesPosted, suggestions.on_entries_posted, batch=suggestions.on_entries_posted_batch
    )
    events.register(CategoryTagged, suggestions.on_category_tagged)
    link_targets.register_all()

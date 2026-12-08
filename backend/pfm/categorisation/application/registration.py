"""Composition root: subscribe to ledger events and fill the category in-use port."""

from __future__ import annotations


def register() -> None:
    from pfm.categorisation.application import in_use, learning, outbox
    from pfm.common import events
    from pfm.ledger.application import categories
    from pfm.ledger.application.events import CategoryTagged, EntriesPosted

    categories.register_in_use_check(in_use.rules_using)
    events.register(EntriesPosted, outbox.on_entries_posted, batch=outbox.on_entries_posted_batch)
    events.register(CategoryTagged, learning.on_category_tagged)

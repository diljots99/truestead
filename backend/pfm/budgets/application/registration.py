"""Composition root: category in-use check and alert evaluation subscriptions."""

from __future__ import annotations


def register() -> None:
    from pfm.budgets.application import alerts, budgets
    from pfm.common import events
    from pfm.ledger.application import categories
    from pfm.ledger.application.events import CategoryTagged, EntriesPosted

    categories.register_in_use_check(budgets.budgets_using)
    events.register(EntriesPosted, alerts.on_entries_posted, batch=alerts.on_entries_posted_batch)
    events.register(CategoryTagged, alerts.on_category_tagged)

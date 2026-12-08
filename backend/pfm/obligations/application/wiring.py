"""Composition root for obligations: ledger events, vault targets and alert resolvers."""

from __future__ import annotations


def connect() -> None:
    from pfm.common import events
    from pfm.ledger.application.events import EntriesPosted
    from pfm.notifications.application import ports as notification_ports
    from pfm.obligations.application import link_targets, matching, reminders, subscriptions

    events.register(
        EntriesPosted, matching.on_entries_posted, batch=matching.on_entries_posted_batch
    )
    link_targets.register_all()
    notification_ports.register_resolver("occurrence", reminders.resolve_occurrence)
    notification_ports.register_resolver("obligation", reminders.resolve_obligation)
    notification_ports.register_resolver("subscription", subscriptions.resolve_for_alert)

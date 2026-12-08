"""Composition root for loans: subscribe to the events of other modules and install adapters."""

from __future__ import annotations


def connect() -> None:
    from pfm.common import events
    from pfm.ledger.application.events import EntriesPosted
    from pfm.loans.application import alerts, soa
    from pfm.loans.application import events as loan_events

    events.register(EntriesPosted, soa.on_entries_posted, batch=soa.on_entries_posted_batch)
    events.register(loan_events.GoldRatePublished, alerts.on_gold_rate_published)
    from pfm.loans.application import adapters

    adapters.install()
    from pfm.loans.application import link_targets, soa_kind

    link_targets.register_all()
    soa_kind.register()

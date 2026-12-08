"""Outbox: posting never fails because of categorisation (research R2, T030)."""

from __future__ import annotations

import logging
from datetime import timedelta

from django.db import transaction

from pfm.categorisation.application import engine
from pfm.categorisation.infrastructure.models import CategorisationQueueItem as Queue
from pfm.common.clock import get_clock
from pfm.ledger.application.events import EntriesPosted

log = logging.getLogger(__name__)
BATCH = 200


def on_entries_posted(event: EntriesPosted) -> None:
    Queue.objects.get_or_create(entry_id=event.entry_id)
    tenant = event.tenant_id

    def kick() -> None:
        from pfm.categorisation.infrastructure.tasks import categorise_entries

        try:
            categorise_entries.delay(str(tenant))
        except Exception:
            log.warning("categorisation_enqueue_failed")

    transaction.on_commit(kick)


def on_entries_posted_batch(batch: list[EntriesPosted]) -> None:
    """Queue every new entry of a bulk posting with one insert and one worker kick."""
    ids = [event.entry_id for event in batch]
    queued = set(Queue.objects.filter(entry_id__in=ids).values_list("entry_id", flat=True))
    tenant = batch[0].tenant_id
    Queue.objects.bulk_create(
        [Queue(tenant_id=tenant, entry_id=i) for i in dict.fromkeys(ids) if i not in queued]
    )

    def kick() -> None:
        from pfm.categorisation.infrastructure.tasks import categorise_entries

        try:
            categorise_entries.delay(str(tenant))
        except Exception:
            log.warning("categorisation_enqueue_failed")

    transaction.on_commit(kick)


def process_pending(older_than_seconds: int = 0) -> int:
    """Categorise queued entries, one transaction per entry. Returns how many were handled."""
    pending = Queue.objects.filter(processed_at__isnull=True)
    if older_than_seconds:
        pending = pending.filter(
            created_at__lte=get_clock().now() - timedelta(seconds=older_than_seconds)
        )
    done = 0
    for item in pending.order_by("created_at")[:BATCH]:
        try:
            engine.categorise_entry(item.entry_id)
        except Exception:
            log.warning("categorisation_failed")
            continue
        Queue.objects.filter(id=item.id).update(processed_at=get_clock().now())
        done += 1
    return done

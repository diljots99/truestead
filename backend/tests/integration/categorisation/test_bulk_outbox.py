"""Entries of a bulk posting are queued for categorisation with one insert and one kick."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import pytest

from pfm.categorisation.application import outbox
from pfm.categorisation.infrastructure.models import CategorisationQueueItem as Queue
from pfm.ledger.application.events import EntriesPosted

pytestmark = pytest.mark.django_db


def test_a_batch_queues_new_entries_once_and_kicks_after_commit(
    household: Any, django_capture_on_commit_callbacks: Any, settings: Any
) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    day = dt.date(2026, 11, 3)
    first, second = uuid.uuid4(), uuid.uuid4()
    tenant = household["tenant"].id

    def make(entry_id: uuid.UUID) -> EntriesPosted:
        return EntriesPosted(tenant, entry_id, "expense", day, ())

    Queue.objects.create(entry_id=first)  # queued already
    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        outbox.on_entries_posted_batch([make(first), make(second), make(second)])
    assert Queue.objects.filter(entry_id__in=[first, second]).count() == 2
    assert len(callbacks) == 1

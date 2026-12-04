"""Marks a household dirty when something that feeds the forecast changes (R12).

Many postings inside the debounce window cause one run: only the first mark schedules a task.
"""

from __future__ import annotations

import uuid
from typing import Any

from django.core.cache import cache
from django.db import transaction

from pfm.forecast.infrastructure import tasks


def mark_dirty(tenant_id: uuid.UUID) -> bool:
    """True when this call scheduled the refresh (the first mark inside the window)."""
    scheduled = cache.add(tasks.debounce_key(tenant_id), 1, timeout=tasks.DEBOUNCE_SECONDS * 4)
    if scheduled:
        transaction.on_commit(
            lambda: tasks.refresh_forecast.apply_async(
                args=[str(tenant_id)], countdown=tasks.DEBOUNCE_SECONDS
            )
        )
    return bool(scheduled)


def on_event(event: Any) -> None:
    """Handler for EntriesPosted and the source change events (each carries its tenant id)."""
    mark_dirty(event.tenant_id)

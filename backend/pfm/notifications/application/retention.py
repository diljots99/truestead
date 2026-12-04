"""Retention: delivery history is kept 24 months, then purged (OQ-9). Audit is kept."""

from __future__ import annotations

import datetime as dt

from pfm.notifications.infrastructure.models import Alert, DeliveryAttempt, Notification


def purge_before(cutoff: dt.datetime) -> int:
    removed = DeliveryAttempt.objects.filter(at__lt=cutoff).delete()[0]
    removed += Notification.objects.filter(created_at__lt=cutoff).delete()[0]
    removed += Alert.objects.filter(
        state__in=["dispatched", "cancelled"], scheduled_for__lt=cutoff
    ).delete()[0]
    return removed

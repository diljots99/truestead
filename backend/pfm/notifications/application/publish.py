"""publish_alert: the single entry point every producer uses (T024, OQ-13).

Alerts are deduplicated by key. An alert is a promise to tell one member about one or more items;
what is said, and whether it is still true, is decided when it is dispatched.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from typing import Any

from django.db import IntegrityError, transaction

from pfm.common.problems import Problem
from pfm.notifications.application import bootstrap
from pfm.notifications.domain.types import ALERT_TYPES
from pfm.notifications.infrastructure.models import Alert


class UnknownAlertType(Problem):
    code = "unknown_alert_type"
    title = "Unknown alert type"


def publish_alert(
    recipient_member_id: uuid.UUID,
    alert_type: str,
    scheduled_for: dt.datetime,
    items: Sequence[dict[str, Any]],
    dedupe_key: str,
) -> Alert:
    """Create the alert, or return the existing one with the same key."""
    if alert_type not in ALERT_TYPES:
        raise UnknownAlertType(f"{alert_type} is not an alert type.")
    existing = Alert.objects.filter(dedupe_key=dedupe_key).first()
    if existing is not None:
        return existing  # type: ignore[no-any-return]
    bootstrap.ensure_member(recipient_member_id)
    try:
        with transaction.atomic():
            return Alert.objects.create(  # type: ignore[no-any-return]
                recipient_member_id=recipient_member_id,
                alert_type=alert_type,
                scheduled_for=scheduled_for,
                originally_due=scheduled_for,
                items=[{"ref_type": i["ref_type"], "ref_id": str(i["ref_id"])} for i in items],
                dedupe_key=dedupe_key,
            )
    except IntegrityError:  # pragma: no cover - a concurrent publisher won the race
        return Alert.objects.get(dedupe_key=dedupe_key)  # type: ignore[no-any-return]


def cancel_alerts(prefix: str, reason: str) -> int:
    """Cancel every still-scheduled alert whose key starts with `prefix` (paid, waived, covered)."""
    return Alert.objects.filter(state="scheduled", dedupe_key__startswith=prefix).update(
        state="cancelled", cancel_reason=reason
    )


def notify_in_app_once(
    member_id: uuid.UUID, dedupe_key: str, title: str, body: str, deep_link: str, now: dt.datetime
) -> bool:
    """Put one plain notice in the member's inbox, once per key. True if it was created."""
    from pfm.notifications.infrastructure.models import Notification

    bootstrap.ensure_member(member_id)
    try:
        with transaction.atomic():
            alert = Alert.objects.create(
                recipient_member_id=member_id,
                alert_type="bill_reminder",
                scheduled_for=now,
                originally_due=now,
                items=[],
                dedupe_key=dedupe_key,
                state="dispatched",
            )
    except IntegrityError:
        return False
    Notification.objects.create(
        member_id=member_id,
        alert=alert,
        title=title,
        body=body,
        deep_link=deep_link,
        created_at=now,
    )
    return True


def scheduled_by_prefix(prefix: str) -> list[tuple[dt.datetime, str]]:
    """(time, state) of alerts whose key starts with `prefix`, for showing "reminders set"."""
    rows = Alert.objects.filter(dedupe_key__startswith=prefix).order_by("scheduled_for")
    return list({(a.scheduled_for, a.state) for a in rows})

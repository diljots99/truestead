"""Dispatch tick: turn due alerts into per-channel attempts (research R8, SC-003).

Runs every five minutes. It re-reads live status at send time, combines everything due for one
member at one scheduled time into one message per channel, shifts non-in-app delivery out of
quiet hours, and then sends what is due. Catching up after downtime is automatic: an alert due
earlier is simply still scheduled.
"""

from __future__ import annotations

import datetime as dt
import uuid

from django.db import transaction

from pfm.common.ids import uuid7
from pfm.notifications.application import bootstrap, delivery
from pfm.notifications.domain.combine import Due, combine
from pfm.notifications.domain.quiet_hours import shift_out_of_quiet
from pfm.notifications.domain.types import IN_APP
from pfm.notifications.infrastructure.models import (
    Alert,
    DeliveryAttempt,
    MemberPreferences,
    NotificationChannel,
)


def lag_seconds(alert: Alert, now: dt.datetime) -> float:
    """Metric `reminder_dispatch_lag_seconds`: how long after its time the alert was handled."""
    return max((now - alert.scheduled_for).total_seconds(), 0.0)


def _cancel(alert: Alert, reason: str) -> None:
    alert.state, alert.cancel_reason = "cancelled", reason
    alert.save()


def _skip(
    alert: Alert, channel: NotificationChannel, batch: uuid.UUID, status: str, now: dt.datetime
) -> None:
    DeliveryAttempt.objects.create(
        alert=alert,
        batch_id=batch,
        channel=channel,
        status=status,
        first_attempt_at=now,
        at=now,
    )


@transaction.atomic
def dispatch_due(now: dt.datetime) -> dict[str, float]:
    """Handle every alert due at `now`. Returns counts and the worst lag, for metrics."""
    due = list(Alert.objects.select_for_update().filter(state="scheduled", scheduled_for__lte=now))
    live: list[Alert] = []
    for alert in due:
        _, reason = delivery.live_facts(alert)
        if reason is not None:
            _cancel(alert, reason)
        else:
            live.append(alert)
    by_id = {a.id: a for a in live}
    groups = combine(Due(a.id, a.recipient_member_id, a.alert_type, a.scheduled_for) for a in live)
    worst = 0.0
    for (member, _when), dues in groups.items():
        bootstrap.ensure_member(member)
        prefs = MemberPreferences.objects.get(member_id=member)
        batch = uuid7()
        for channel in NotificationChannel.objects.filter(
            member_id=member, enabled=True
        ).prefetch_related("alert_types"):
            wanted = {t.alert_type for t in channel.alert_types.all() if t.enabled}
            for item in dues:
                alert = by_id[item.alert_id]
                if alert.alert_type not in wanted:
                    _skip(alert, channel, batch, "skipped_preference", now)
                elif not channel.verified:
                    _skip(alert, channel, batch, "skipped_unverified", now)
                else:
                    at = (
                        now
                        if channel.channel == IN_APP
                        else shift_out_of_quiet(
                            now, prefs.quiet_start, prefs.quiet_end, prefs.time_zone
                        )
                    )
                    DeliveryAttempt.objects.create(
                        alert=alert,
                        batch_id=batch,
                        channel=channel,
                        status="queued",
                        next_retry_at=at,
                        first_attempt_at=now,
                        at=now,
                    )
        for item in dues:
            alert = by_id[item.alert_id]
            worst = max(worst, lag_seconds(alert, now))
            alert.state = "dispatched"
            alert.save()
    sent = delivery.deliver_queued(now)
    return {
        "alerts": float(len(live)),
        "cancelled": float(len(due) - len(live)),
        "sent": float(sent),
        "reminder_dispatch_lag_seconds": worst,
    }

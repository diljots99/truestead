"""Channel health: three failures in a row surface an in-app notice (FR-023)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from pfm.identity.application.membership import Membership
from pfm.notifications.application import audit_events as ae
from pfm.notifications.domain.retry import FAILING_NOTICE_AFTER
from pfm.notifications.infrastructure.models import ChannelHealth, Notification, NotificationChannel

NAMES = {"email": "Email", "web_push": "Browser push", "telegram": "Telegram"}


def record_success(channel: NotificationChannel, now: dt.datetime) -> None:
    health, _ = ChannelHealth.objects.get_or_create(channel=channel)
    health.consecutive_failures = 0
    health.last_success_at = now
    health.notice_open = False
    health.save()


def record_failure(channel: NotificationChannel, now: dt.datetime) -> None:
    health, _ = ChannelHealth.objects.get_or_create(channel=channel)
    health.consecutive_failures += 1
    health.last_failure_at = now
    if health.consecutive_failures >= FAILING_NOTICE_AFTER and not health.notice_open:
        health.notice_open = True
        _notify(channel, now)
        ae.audit(ae.CHANNEL_FAILING, channel.id, after={"channel": channel.channel})
    health.save()


def _notify(channel: NotificationChannel, now: dt.datetime) -> None:
    name = NAMES.get(channel.channel, channel.channel)
    owners = list(
        Membership.objects.filter(role="owner", active=True).values_list("person_id", flat=True)
    )
    for member in {channel.member_id, *owners}:
        Notification.objects.create(
            member_id=member,
            title=f"{name} reminders are not getting through",
            body=(
                f"We could not send {name} messages three times in a row. "
                "Check the address under Settings → Notifications. Reminders still arrive in-app."
            ),
            deep_link="/settings/notifications",
            created_at=now,
        )


def owner_view() -> list[dict[str, Any]]:
    """Failures per member and channel, with no addresses."""
    rows = ChannelHealth.objects.select_related("channel").filter(channel__channel__in=list(NAMES))
    return [
        {
            "member_id": str(h.channel.member_id),
            "channel": h.channel.channel,
            "consecutive_failures": h.consecutive_failures,
            "last_success_at": h.last_success_at,
        }
        for h in rows.order_by("channel__member_id", "channel__channel")
    ]

"""Seed the six channel rows for a member (FR-016, FR-017).

In-app is enabled and verified, with every alert type on. Email, web push and Telegram start off
and unverified with no alert type chosen. WhatsApp and SMS exist as "coming soon" and cannot be
enabled. Rows are created the first time a member's settings are needed.
"""

from __future__ import annotations

import datetime as dt
import uuid

from django.db import transaction

from pfm.common.clock import get_clock
from pfm.notifications.domain.types import ALERT_TYPES, CHANNELS, COMING_SOON, IN_APP
from pfm.notifications.infrastructure.models import (
    ChannelAlertType,
    ChannelHealth,
    MemberPreferences,
    NotificationChannel,
)


@transaction.atomic
def ensure_member(member_id: uuid.UUID) -> None:
    if NotificationChannel.objects.filter(member_id=member_id).count() == len(CHANNELS):
        return
    for name in CHANNELS:
        in_app = name == IN_APP
        channel, created = NotificationChannel.objects.get_or_create(
            member_id=member_id,
            channel=name,
            defaults={
                "availability": "coming_soon" if name in COMING_SOON else "available",
                "enabled": in_app,
                "verified": in_app,
                "verified_at": get_clock().now() if in_app else None,
            },
        )
        if created:
            for alert_type in ALERT_TYPES:
                ChannelAlertType.objects.create(
                    channel=channel, alert_type=alert_type, enabled=in_app
                )
            ChannelHealth.objects.create(channel=channel)
    MemberPreferences.objects.get_or_create(
        member_id=member_id, defaults={"quiet_start": dt.time(22, 0), "quiet_end": dt.time(8, 0)}
    )

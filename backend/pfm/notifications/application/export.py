"""The owner's data export and verifiable delete for notifications (T149, Principle X).

Addresses are exported as the hint only, never in the clear. Delivery previews are the minimised
text that was sent.
"""

from __future__ import annotations

from typing import Any

from pfm.notifications.infrastructure.models import (
    Alert,
    DeliveryAttempt,
    MemberPreferences,
    Notification,
    NotificationChannel,
)


def export_data() -> dict[str, Any]:
    return {
        "channels": [
            {
                "member_id": str(c.member_id),
                "channel": c.channel,
                "enabled": c.enabled,
                "verified": c.verified,
                "address_hint": c.address_hint,
                "include_amounts": c.include_amounts,
            }
            for c in NotificationChannel.objects.order_by("member_id", "channel")
        ],
        "preferences": [
            {
                "member_id": str(p.member_id),
                "quiet_start": str(p.quiet_start),
                "quiet_end": str(p.quiet_end),
                "time_zone": p.time_zone,
            }
            for p in MemberPreferences.objects.all()
        ],
        "alerts": [
            {
                "id": str(a.id),
                "type": a.alert_type,
                "state": a.state,
                "scheduled_for": a.scheduled_for,
            }
            for a in Alert.objects.order_by("scheduled_for")
        ],
        "notifications": [
            {"title": n.title, "body": n.body, "created_at": n.created_at}
            for n in Notification.objects.order_by("created_at")
        ],
        "deliveries": [
            {
                "channel": d.channel.channel,
                "status": d.status,
                "at": d.at,
                "preview": d.rendered_preview,
            }
            for d in DeliveryAttempt.objects.select_related("channel").order_by("at")
        ],
    }


def purge_data() -> dict[str, int]:
    """Delete every notification record of the household; returns counts for the receipt."""
    counts = {
        "deliveries": DeliveryAttempt.objects.all().delete()[0],
        "notifications": Notification.objects.all().delete()[0],
        "alerts": Alert.objects.all().delete()[0],
        "channels": NotificationChannel.objects.all().delete()[0],
        "preferences": MemberPreferences.objects.all().delete()[0],
    }
    return counts

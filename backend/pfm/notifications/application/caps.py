"""Provider usage caps and fallback (FR-024). A capped channel defers; in-app always delivers."""

from __future__ import annotations

import datetime as dt

from pfm.identity.application.membership import Membership
from pfm.notifications.application import audit_events as ae
from pfm.notifications.infrastructure.models import Notification, ProviderUsage


def _month(day: dt.date) -> dt.date:
    return day.replace(day=1)


def set_cap(channel: str, day: dt.date, cap: int | None) -> None:
    usage, _ = ProviderUsage.objects.get_or_create(channel=channel, month=_month(day))
    usage.cap = cap
    usage.save()


def allow(channel: str, now: dt.datetime) -> bool:
    """True if a send may go out now. Counts it; on the first refusal tells the owner once."""
    usage, _ = ProviderUsage.objects.get_or_create(channel=channel, month=_month(now.date()))
    if usage.cap is not None and usage.sent_count >= usage.cap:
        if usage.sent_count == usage.cap:
            usage.sent_count += 1  # marks the notice as raised; no further sends are counted
            usage.save()
            for owner in Membership.objects.filter(role="owner", active=True):
                Notification.objects.create(
                    member_id=owner.person_id,
                    title="A message channel has reached its limit",
                    body=(
                        "Messages on this channel are paused for the month. "
                        "Reminders keep arriving in the app."
                    ),
                    deep_link="/settings/notifications",
                    created_at=now,
                )
            ae.audit(ae.PROVIDER_CAP_REACHED, usage.id, after={"channel": channel})
        return False
    usage.sent_count += 1
    usage.save()
    return True

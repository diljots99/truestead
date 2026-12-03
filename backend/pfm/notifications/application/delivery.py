"""Delivery: one message per channel per batch, retried with backoff, always logged (FR-022).

An attempt is a row. A failed attempt that may be retried creates the next attempt row, so the
log shows every try. Before each try the live status of every item and the channel's state are
checked again, so a bill paid in the meantime is never sent and a disabled channel stays silent.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections import defaultdict

from django.db import transaction

from pfm.common.clock import household_today
from pfm.notifications.application import caps, health, ports
from pfm.notifications.application.channels import address_of
from pfm.notifications.domain import retry
from pfm.notifications.domain.templates import ItemFacts, Message, render
from pfm.notifications.domain.types import IN_APP
from pfm.notifications.infrastructure.models import Alert, DeliveryAttempt, NotificationChannel


def live_facts(alert: Alert) -> tuple[list[ItemFacts], str | None]:
    """The facts of the still-live items, or the reason the whole alert is now moot."""
    facts: list[ItemFacts] = []
    reason: str | None = None
    for item in alert.items or [{}]:
        if "ref_type" not in item:
            continue
        resolved = ports.resolve(item["ref_type"], uuid.UUID(item["ref_id"]))
        if resolved.live:
            facts.append(resolved.facts)
        else:
            reason = resolved.cancel_reason or "no_longer_due"
    if alert.items and not facts:
        return [], reason or "no_longer_due"
    return facts, None


def build_message(alerts: list[Alert], include_amounts: bool, now: dt.datetime) -> Message | None:
    """One combined message for the alerts that are still live; None if none are."""
    today = household_today(clock=_clock(now))
    by_type: dict[str, list[ItemFacts]] = defaultdict(list)
    for alert in alerts:
        facts, reason = live_facts(alert)
        if reason is None:
            by_type[alert.alert_type].extend(facts or [ItemFacts()])
    if not by_type:
        return None
    messages = [render(t, items, today, include_amounts) for t, items in by_type.items()]
    if len(messages) == 1:
        return messages[0]
    return Message("Reminders", " ".join(m.body for m in messages), messages[0].deep_link)


class _Fixed:
    def __init__(self, at: dt.datetime) -> None:
        self._at = at

    def now(self) -> dt.datetime:
        return self._at


def _clock(now: dt.datetime) -> _Fixed:
    return _Fixed(now)


def deliver_queued(now: dt.datetime) -> int:
    """Send every queued attempt that is due. Returns how many were sent."""
    due = list(
        DeliveryAttempt.objects.filter(status="queued", next_retry_at__lte=now)
        .select_related("channel", "alert")
        .order_by("at")
    )
    groups: dict[tuple[uuid.UUID, uuid.UUID], list[DeliveryAttempt]] = defaultdict(list)
    for attempt in due:
        groups[(attempt.batch_id, attempt.channel_id)].append(attempt)
    sent = 0
    for attempts in groups.values():
        with transaction.atomic():
            sent += int(_deliver_group(attempts, now))
    return sent


def _finish(
    attempts: list[DeliveryAttempt], status: str, now: dt.datetime, **fields: object
) -> None:
    for a in attempts:
        a.status = status
        a.at = now
        for k, v in fields.items():
            setattr(a, k, v)
        a.save()


def _deliver_group(attempts: list[DeliveryAttempt], now: dt.datetime) -> bool:
    channel: NotificationChannel = attempts[0].channel
    if not (channel.enabled and channel.verified):
        _finish(attempts, "cancelled", now, next_retry_at=None)
        return False
    message = build_message([a.alert for a in attempts], channel.include_amounts, now)
    if message is None:
        _finish(attempts, "cancelled", now, next_retry_at=None)
        return False
    if channel.channel != IN_APP and not caps.allow(channel.channel, now):
        _finish(attempts, "deferred_cap", now, next_retry_at=None, rendered_preview=message.body)
        return False
    provider = ports.provider_for(channel.channel)
    result = (
        provider.send(
            ports.SendContext(
                channel.member_id,
                address_of(channel),
                message,
                tuple(a.alert_id for a in attempts),
                now,
            )
        )
        if provider is not None
        else ports.SendResult(False, "provider_unavailable")
    )
    if result.ok:
        _finish(attempts, "sent", now, next_retry_at=None, rendered_preview=message.body)
        health.record_success(channel, now)
        return True
    error = result.error_class or "provider_unavailable"
    first = min(a.first_attempt_at for a in attempts)
    for a in attempts:
        again = retry.next_retry(a.attempt_no, first, now, error)
        a.status, a.at, a.error_class = "failed", now, error
        a.rendered_preview = message.body
        a.next_retry_at = again
        a.save()
        if again is not None:
            DeliveryAttempt.objects.create(
                alert=a.alert,
                batch_id=a.batch_id,
                channel=channel,
                attempt_no=a.attempt_no + 1,
                status="queued",
                next_retry_at=again,
                first_attempt_at=a.first_attempt_at,
                at=now,
            )
    if retry.is_permanent(error):
        channel.verified = False  # the provider says this address can never receive: re-verify
        channel.save()
    health.record_failure(channel, now)
    return False

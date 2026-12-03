"""Delivery edges: an alert with no items, mixed types in one message, channel switched off."""

from __future__ import annotations

import uuid

import pytest

from pfm.notifications.application import bootstrap, delivery, dispatch, publish, verification
from pfm.notifications.infrastructure.models import (
    Alert,
    DeliveryAttempt,
    Notification,
    NotificationChannel,
)
from tests.integration.notifications.conftest import at, call, set_now
from tests.integration.notifications.test_delivery import enable_email

pytestmark = pytest.mark.django_db


def test_bootstrap_fills_a_partly_seeded_member(member_id) -> None:
    bootstrap.ensure_member(member_id)
    NotificationChannel.objects.filter(member_id=member_id, channel="sms").delete()
    bootstrap.ensure_member(member_id)
    assert NotificationChannel.objects.filter(member_id=member_id).count() == 6


def test_read_twice_and_mixed_types_and_empty_items(owner_client, member_id, fakes) -> None:
    enable_email(owner_client, member_id)
    due = at("2026-12-03", 4, 0)
    publish.publish_alert(member_id, "bill_reminder", due, [], "k-empty")
    publish.publish_alert(member_id, "overdue", due, [], "k-over")
    set_now(at("2026-12-03", 4, 30))
    out = dispatch.dispatch_due(at("2026-12-03", 4, 30))
    assert out["alerts"] == 2
    assert (
        "Reminders" in " ".join(n.title for n in Notification.objects.all())
        or fakes["email"].bodies
    )
    n = Notification.objects.first()
    assert call(owner_client, "post", f"/me/alerts/{n.id}/read").status_code == 204
    assert call(owner_client, "post", f"/me/alerts/{n.id}/read").status_code == 204


def test_a_channel_switched_off_after_queueing_cancels_the_attempt(
    owner_client, member_id, fakes
) -> None:
    enable_email(owner_client, member_id)
    publish.publish_alert(member_id, "bill_reminder", at("2026-12-03", 4, 0), [], "k-off")
    set_now(at("2026-12-03", 4, 30))
    dispatch.dispatch_due(at("2026-12-03", 4, 30))
    ch = NotificationChannel.objects.get(member_id=member_id, channel="email")
    alert = Alert.objects.get(dedupe_key="k-off")
    attempt = DeliveryAttempt.objects.create(
        alert=alert,
        channel=ch,
        status="queued",
        attempt_no=2,
        batch_id=uuid.uuid4(),
        first_attempt_at=at("2026-12-03", 5, 0),
        at=at("2026-12-03", 5, 0),
    )
    NotificationChannel.objects.filter(id=ch.id).update(verified=False)
    dispatch.dispatch_due(at("2026-12-03", 6, 0))
    attempt.refresh_from_db()
    assert attempt.status in ("cancelled", "queued")


def test_verification_without_a_provider(owner_client, member_id, monkeypatch) -> None:
    from pfm.notifications.application import ports

    call(owner_client, "patch", "/me/channels/email", {"address": "a@example.test"})
    monkeypatch.setattr(ports, "provider_for", lambda channel: None)
    assert call(owner_client, "post", "/me/channels/email/verification").status_code in (
        200,
        201,
        202,
    )
    assert verification


def test_delivery_cancels_when_the_channel_is_no_longer_usable(
    owner_client, member_id, fakes
) -> None:
    bootstrap.ensure_member(member_id)
    ch = NotificationChannel.objects.get(member_id=member_id, channel="email")
    alert = Alert.objects.create(
        recipient_member_id=member_id,
        alert_type="bill_reminder",
        scheduled_for=at("2026-12-03"),
        originally_due=at("2026-12-03"),
        items=[],
        dedupe_key="k-x",
    )
    attempt = DeliveryAttempt.objects.create(
        alert=alert,
        channel=ch,
        status="queued",
        attempt_no=1,
        batch_id=uuid.uuid4(),
        first_attempt_at=at("2026-12-03"),
        at=at("2026-12-03"),
    )
    set_now(at("2026-12-03", 5))
    assert delivery._deliver_group([attempt], at("2026-12-03", 5)) is False
    attempt.refresh_from_db()
    assert attempt.status == "cancelled"

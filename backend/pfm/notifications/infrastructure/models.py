"""Notification tables (data-model.md). No full account numbers, no raw provider payloads."""

from __future__ import annotations

import datetime as dt

from django.db import models

from pfm.common.ids import uuid7
from pfm.common.tenancy import TenantOwnedModel

CHANNEL_CHOICES = [(c, c) for c in ("in_app", "email", "web_push", "telegram", "whatsapp", "sms")]
ALERT_CHOICES = [
    (a, a)
    for a in (
        "bill_reminder",
        "overdue",
        "low_balance",
        "renewal_trial",
        "subscription",
        "budget",
        "unusual_spending",
        "import_result",
    )
]


class NotificationChannel(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    member_id = models.UUIDField()
    channel = models.CharField(max_length=10, choices=CHANNEL_CHOICES)
    availability = models.CharField(max_length=12, default="available")
    enabled = models.BooleanField(default=False)
    verified = models.BooleanField(default=False)
    address_enc = models.BinaryField(null=True, blank=True)
    address_hint = models.TextField(null=True, blank=True)
    include_amounts = models.BooleanField(default=False)
    verified_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "nt_channel"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant_id", "member_id", "channel"], name="nt_channel_member_unique"
            )
        ]


class ChannelAlertType(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    channel = models.ForeignKey(
        NotificationChannel, on_delete=models.CASCADE, related_name="alert_types"
    )
    alert_type = models.CharField(max_length=20, choices=ALERT_CHOICES)
    enabled = models.BooleanField(default=False)

    class Meta:
        db_table = "nt_channel_alert_type"
        constraints = [
            models.UniqueConstraint(fields=["channel", "alert_type"], name="nt_alert_type_unique")
        ]


class VerificationChallenge(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    channel = models.ForeignKey(NotificationChannel, on_delete=models.CASCADE)
    code_hash = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    attempts = models.SmallIntegerField(default=0)
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "nt_verification"


class MemberPreferences(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    member_id = models.UUIDField()
    quiet_start = models.TimeField(default=dt.time(22, 0))
    quiet_end = models.TimeField(default=dt.time(8, 0))
    time_zone = models.CharField(max_length=64, default="Asia/Kolkata")

    class Meta:
        db_table = "nt_member_preferences"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "member_id"], name="nt_prefs_member")
        ]


class Alert(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    recipient_member_id = models.UUIDField()
    alert_type = models.CharField(max_length=20, choices=ALERT_CHOICES)
    scheduled_for = models.DateTimeField()
    originally_due = models.DateTimeField()
    items = models.JSONField(default=list)
    state = models.CharField(max_length=10, default="scheduled")
    dedupe_key = models.CharField(max_length=200)
    cancel_reason = models.CharField(max_length=30, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "nt_alert"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "dedupe_key"], name="nt_alert_dedupe")
        ]
        indexes = [
            models.Index(fields=["tenant_id", "state", "scheduled_for"], name="nt_alert_due")
        ]


class Notification(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    member_id = models.UUIDField()
    alert = models.ForeignKey(Alert, null=True, blank=True, on_delete=models.SET_NULL)
    title = models.TextField()
    body = models.TextField()
    deep_link = models.TextField()
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField()

    class Meta:
        db_table = "nt_notification"
        indexes = [
            models.Index(fields=["tenant_id", "member_id", "-created_at"], name="nt_note_member")
        ]


class DeliveryAttempt(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    alert = models.ForeignKey(Alert, on_delete=models.CASCADE, related_name="attempts")
    batch_id = models.UUIDField()
    channel = models.ForeignKey(NotificationChannel, on_delete=models.CASCADE)
    attempt_no = models.SmallIntegerField(default=1)
    status = models.CharField(max_length=20)
    next_retry_at = models.DateTimeField(null=True, blank=True)
    error_class = models.CharField(max_length=40, null=True, blank=True)
    rendered_preview = models.TextField(default="")
    first_attempt_at = models.DateTimeField()
    at = models.DateTimeField()

    class Meta:
        db_table = "nt_delivery_attempt"
        indexes = [
            models.Index(fields=["tenant_id", "status", "next_retry_at"], name="nt_attempt_due")
        ]


class ChannelHealth(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    channel = models.OneToOneField(NotificationChannel, on_delete=models.CASCADE)
    consecutive_failures = models.IntegerField(default=0)
    last_success_at = models.DateTimeField(null=True, blank=True)
    last_failure_at = models.DateTimeField(null=True, blank=True)
    notice_open = models.BooleanField(default=False)

    class Meta:
        db_table = "nt_channel_health"


class ProviderUsage(TenantOwnedModel):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    channel = models.CharField(max_length=10)
    month = models.DateField()
    sent_count = models.IntegerField(default=0)
    cap = models.IntegerField(null=True, blank=True)

    class Meta:
        db_table = "nt_provider_usage"
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "channel", "month"], name="nt_usage_month")
        ]

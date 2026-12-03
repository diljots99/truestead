"""Vocabulary shared by the notifications layers (data-model.md NotificationChannel, Alert)."""

from __future__ import annotations

IN_APP = "in_app"
CHANNELS = ("in_app", "email", "web_push", "telegram", "whatsapp", "sms")
COMING_SOON = ("whatsapp", "sms")
ALERT_TYPES = (
    "bill_reminder",
    "overdue",
    "low_balance",
    "renewal_trial",
    "subscription",
    "budget",
    "unusual_spending",
    "import_result",
)

"""Email adapter (SMTP through Django; MailHog in development)."""

from __future__ import annotations

import smtplib

from django.conf import settings
from django.core.mail import send_mail

from pfm.notifications.domain.provider import SendContext, SendResult


class EmailChannel:
    def send(self, ctx: SendContext) -> SendResult:
        if not ctx.address:
            return SendResult(False, "invalid_address")
        try:
            send_mail(
                ctx.message.title,
                f"{ctx.message.body}\n\nOpen Truestead: {ctx.message.deep_link}",
                getattr(settings, "EMAIL_FROM", "reminders@truestead.invalid"),
                [ctx.address],
                fail_silently=False,
            )
        except smtplib.SMTPRecipientsRefused:
            return SendResult(False, "invalid_address")
        except (smtplib.SMTPException, OSError):
            return SendResult(False, "provider_unavailable")
        return SendResult(True)

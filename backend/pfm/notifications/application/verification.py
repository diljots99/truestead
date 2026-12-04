"""Verification: single-use hashed codes, 15-minute expiry, attempt limit (FR-017, FR-021)."""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import secrets
import uuid
from typing import Any

from django.conf import settings
from django.db import transaction

from pfm.audit.application.services import AuditActor
from pfm.common.clock import get_clock
from pfm.common.problems import Problem
from pfm.notifications.application import audit_events as ae
from pfm.notifications.application import ports
from pfm.notifications.application.channels import ChannelComingSoon, address_of, get_channel
from pfm.notifications.domain.templates import Message
from pfm.notifications.domain.types import COMING_SOON, IN_APP
from pfm.notifications.infrastructure.models import NotificationChannel, VerificationChallenge

EXPIRY = dt.timedelta(minutes=15)
MAX_ATTEMPTS = 5
METHOD = {"email": "email_link", "telegram": "telegram_code", "web_push": "push_test"}


class InvalidCode(Problem):
    code = "invalid_code"
    title = "That code is not right"


class NothingToVerify(Problem):
    code = "nothing_to_verify"
    title = "There is nothing to verify"


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def start(member_id: uuid.UUID, channel: str) -> dict[str, Any]:
    row = get_channel(member_id, channel)
    if channel in COMING_SOON:
        raise ChannelComingSoon("This channel is not available yet.")
    if channel == IN_APP:
        raise NothingToVerify("In-app alerts need no verification.")
    address = address_of(row)
    if channel != "telegram" and not address:
        raise NothingToVerify("Add an address first.")
    now = get_clock().now()
    code = secrets.token_urlsafe(9)
    VerificationChallenge.objects.create(
        channel=row, code_hash=_hash(code), expires_at=now + EXPIRY
    )
    link = None
    if channel == "telegram":
        bot = getattr(settings, "TELEGRAM_BOT_NAME", "") or "truestead_bot"
        link = f"https://t.me/{bot}?start={code}"  # the code travels only inside the link
    else:
        body = f"Your Truestead verification code is {code}. It works once, for 15 minutes."
        provider = ports.provider_for(channel)
        if provider is not None:
            provider.send(
                ports.SendContext(
                    member_id,
                    address,
                    Message("Verify this channel", body, "/settings/notifications"),
                    (),
                    now,
                    purpose="verification",
                )
            )
    return {"method": METHOD[channel], "deep_link": link, "expires_at": (now + EXPIRY).isoformat()}


def complete(
    audit_actor: AuditActor, member_id: uuid.UUID, channel: str, code: str
) -> NotificationChannel:
    row = get_channel(member_id, channel)
    now = get_clock().now()
    # The failed-attempt count must be committed, so the error is raised after the block closes.
    with transaction.atomic():
        challenge = (
            VerificationChallenge.objects.select_for_update()
            .filter(channel=row, used_at__isnull=True, expires_at__gt=now)
            .order_by("-created_at")
            .first()
        )
        if challenge is None:
            problem = "That code has expired. Ask for a new one."
        elif challenge.attempts >= MAX_ATTEMPTS:
            problem = "Too many tries. Ask for a new code."
        elif not hmac.compare_digest(challenge.code_hash, _hash(code.strip())):
            challenge.attempts += 1
            challenge.save()
            problem = "That code is not right."
        else:
            challenge.used_at = now
            challenge.save()
            row.verified = True
            row.verified_at = now
            row.save()
            ae.audit(ae.CHANNEL_VERIFIED, row.id, after={"channel": channel}, actor=audit_actor)
            return row
    raise InvalidCode(problem)


def bind_telegram_chat(code: str, chat_id: str, member_id: uuid.UUID | None = None) -> bool:
    """The bot received `/start <code>` from a chat: bind that chat to the member who asked.

    Returns False when the code is unknown, used or expired. The chat id is stored encrypted.
    """
    from pfm.common import fieldcrypt
    from pfm.notifications.application.channels import PURPOSE, hint_for

    now = get_clock().now()
    challenge = (
        VerificationChallenge.objects.select_related("channel")
        .filter(code_hash=_hash(code), used_at__isnull=True, expires_at__gt=now)
        .first()
    )
    if challenge is None or challenge.channel.channel != "telegram":
        return False
    row = challenge.channel
    row.address_enc = fieldcrypt.seal(PURPOSE, chat_id)
    row.address_hint = hint_for("telegram", chat_id)
    row.verified = True
    row.verified_at = now
    row.save()
    challenge.used_at = now
    challenge.save()
    ae.audit(ae.CHANNEL_VERIFIED, row.id, after={"channel": "telegram"})
    return True

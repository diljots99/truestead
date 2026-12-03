"""Web push adapter (VAPID). The subscription is stored encrypted as the channel address."""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from django.conf import settings

from pfm.notifications.domain.provider import SendContext, SendResult

Sender = Callable[..., Any]


def _default_sender(**kwargs: Any) -> Any:
    from pywebpush import webpush  # imported late: a deployment without push keeps working

    return webpush(**kwargs)


class WebPushChannel:
    def __init__(self, sender: Sender = _default_sender) -> None:
        self._sender = sender

    def send(self, ctx: SendContext) -> SendResult:
        key = getattr(settings, "VAPID_PRIVATE_KEY", "")
        if not key:
            return SendResult(False, "provider_unavailable")
        if not ctx.address:
            return SendResult(False, "invalid_address")
        try:
            subscription = json.loads(ctx.address)
        except ValueError:
            return SendResult(False, "invalid_address")
        payload = json.dumps(
            {"title": ctx.message.title, "body": ctx.message.body, "url": ctx.message.deep_link}
        )
        try:
            self._sender(
                subscription_info=subscription,
                data=payload,
                vapid_private_key=key,
                vapid_claims={
                    "sub": "mailto:" + getattr(settings, "EMAIL_FROM", "owner@truestead.invalid")
                },
            )
        except Exception as exc:  # the library raises its own error type with a response
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status in (404, 410):
                return SendResult(False, "unsubscribed")
            return SendResult(False, "provider_unavailable")
        return SendResult(True)

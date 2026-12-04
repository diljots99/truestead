"""Telegram adapter: the Bot API over httpx with timeouts. The bot token is deployment config."""

from __future__ import annotations

from collections.abc import Callable

import httpx
from django.conf import settings

from pfm.notifications.domain.provider import SendContext, SendResult

API = "https://api.telegram.org"
ClientFactory = Callable[[], httpx.Client]


def _default_client() -> httpx.Client:
    return httpx.Client(timeout=httpx.Timeout(10.0))


class TelegramChannel:
    def __init__(self, client_factory: ClientFactory = _default_client) -> None:
        self._client_factory = client_factory

    def send(self, ctx: SendContext) -> SendResult:
        token = getattr(settings, "TELEGRAM_BOT_TOKEN", "")
        if not token:
            return SendResult(False, "provider_unavailable")
        if not ctx.address:
            return SendResult(False, "invalid_address")
        text = f"{ctx.message.title}\n{ctx.message.body}"
        try:
            with self._client_factory() as client:
                response = client.post(
                    f"{API}/bot{token}/sendMessage", json={"chat_id": ctx.address, "text": text}
                )
        except httpx.HTTPError:
            return SendResult(False, "provider_unavailable")
        if response.status_code == 200:
            return SendResult(True)
        if response.status_code == 403:
            return SendResult(False, "bot_blocked")
        if response.status_code == 400:
            return SendResult(False, "invalid_address")
        return SendResult(False, "provider_unavailable")

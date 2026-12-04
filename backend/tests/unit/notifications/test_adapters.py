"""Channel adapters with a stub transport: no network, no real credentials."""

from __future__ import annotations

import datetime as dt
import json
import uuid

import httpx
import pytest
from django.core import mail

from pfm.notifications.domain.provider import SendContext
from pfm.notifications.domain.templates import Message
from pfm.notifications.infrastructure.channels.email import EmailChannel
from pfm.notifications.infrastructure.channels.telegram import TelegramChannel
from pfm.notifications.infrastructure.channels.web_push import WebPushChannel


def ctx(address: str | None) -> SendContext:
    return SendContext(
        uuid.uuid4(),
        address,
        Message("Title", "Body", "/alerts"),
        (),
        dt.datetime(2026, 12, 1, tzinfo=dt.UTC),
    )


def test_email_sends_and_refuses_without_an_address(settings) -> None:
    settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    assert EmailChannel().send(ctx(None)).error_class == "invalid_address"
    assert EmailChannel().send(ctx("a@example.test")).ok
    assert mail.outbox[0].to == ["a@example.test"]


def test_email_failures_are_classified(settings, monkeypatch) -> None:
    import smtplib

    from pfm.notifications.infrastructure.channels import email

    for exc, expected in (
        (smtplib.SMTPRecipientsRefused({}), "invalid_address"),
        (smtplib.SMTPException("x"), "provider_unavailable"),
        (OSError("down"), "provider_unavailable"),
    ):

        def boom(*a, _e=exc, **k):
            raise _e

        monkeypatch.setattr(email, "send_mail", boom)
        assert EmailChannel().send(ctx("a@example.test")).error_class == expected


@pytest.mark.parametrize(
    ("status", "expected"),
    [(200, None), (403, "bot_blocked"), (400, "invalid_address"), (500, "provider_unavailable")],
)
def test_telegram_status_codes(settings, status, expected) -> None:
    settings.TELEGRAM_BOT_TOKEN = "test-token"
    channel = TelegramChannel(
        lambda: httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(status)))
    )
    result = channel.send(ctx("123"))
    assert result.error_class == expected and result.ok == (expected is None)


def test_telegram_guards_and_transport_errors(settings) -> None:
    settings.TELEGRAM_BOT_TOKEN = ""
    assert TelegramChannel().send(ctx("1")).error_class == "provider_unavailable"
    settings.TELEGRAM_BOT_TOKEN = "t"
    assert TelegramChannel().send(ctx(None)).error_class == "invalid_address"

    def down(request):
        raise httpx.ConnectError("no route")

    broken = TelegramChannel(lambda: httpx.Client(transport=httpx.MockTransport(down)))
    assert broken.send(ctx("1")).error_class == "provider_unavailable"
    assert isinstance(TelegramChannel()._client_factory(), httpx.Client)


def test_web_push_paths(settings) -> None:
    sent = []
    channel = WebPushChannel(lambda **kw: sent.append(kw))
    settings.VAPID_PRIVATE_KEY = ""
    assert channel.send(ctx("{}")).error_class == "provider_unavailable"
    settings.VAPID_PRIVATE_KEY = "test-key"
    assert channel.send(ctx(None)).error_class == "invalid_address"
    assert channel.send(ctx("not json")).error_class == "invalid_address"
    assert channel.send(ctx(json.dumps({"endpoint": "https://push.example.test/x"}))).ok
    assert sent and json.loads(sent[0]["data"])["title"] == "Title"

    class Gone(Exception):
        response = type("R", (), {"status_code": 410})()

    def gone(**kw):
        raise Gone

    assert WebPushChannel(gone).send(ctx("{}")).error_class == "unsubscribed"

    def other(**kw):
        raise RuntimeError("x")

    assert WebPushChannel(other).send(ctx("{}")).error_class == "provider_unavailable"


def test_default_web_push_sender_calls_the_library(monkeypatch) -> None:
    import pywebpush

    from pfm.notifications.infrastructure.channels import web_push

    monkeypatch.setattr(pywebpush, "webpush", lambda **kw: "sent")
    assert web_push._default_sender(a=1) == "sent"

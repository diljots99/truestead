"""Mailbox, alert, reader and AI-reading endpoints; AI reads always go to review."""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

import httpx
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from pfm.ingestion.application import ai_reading, mailboxes
from pfm.ingestion.infrastructure.ai.anthropic import AnthropicReader
from pfm.ingestion.infrastructure.ai.openai_compatible import OpenAiCompatibleReader
from pfm.ingestion.infrastructure.ai.port import AiError, Completion
from pfm.ingestion.infrastructure.mail.fake import FakeMailbox
from pfm.ingestion.infrastructure.mail.rest import GmailClient, GraphClient
from tests.unit.ingestion.samples import gen

pytestmark = pytest.mark.django_db
KEY = "hdfc.bank_account.pdf"


def test_mailbox_api_never_returns_the_credential(owner_client: Any) -> None:
    body = {
        "provider": "imap",
        "address": "o@example.test",
        "credential_kind": "app_password",
        "credential": "super-secret-app-pass",
        "start_date": "2026-10-01",
        "imap_host": "imap.example.test",
        "senders": [{"sender_address": "statements@bank.test", "accepts": "both"}],
    }
    created = owner_client.post("/api/v1/mailboxes", body, format="json")
    assert created.status_code == 201 and "super-secret" not in created.content.decode()
    mid = created.json()["id"]
    assert "super-secret" not in owner_client.get("/api/v1/mailboxes").content.decode()
    patched = owner_client.patch(
        f"/api/v1/mailboxes/{mid}", {"start_date": "2026-09-01"}, format="json"
    )
    assert patched.json()["start_date"] == "2026-09-01"
    box = FakeMailbox()
    mailboxes.set_client_factory(lambda m, s: box)
    try:
        assert owner_client.post(f"/api/v1/mailboxes/{mid}/collect").status_code == 202
    finally:
        mailboxes.set_client_factory(None)
    assert box.listed[0].since == dt.date(2026, 9, 1)
    assert owner_client.delete(f"/api/v1/mailboxes/{mid}").status_code == 204
    assert owner_client.get("/api/v1/alerts/discrepancies").json() == []


def test_readers_listing_and_retire(owner_client: Any) -> None:
    listed = owner_client.get("/api/v1/readers").json()
    assert {r["key"] for r in listed} >= {"hdfc.bank_account.pdf", "sbicard.credit_card.pdf"}
    assert all(r["id"] is None for r in listed if r["kind"] == "builtin")
    assert (
        owner_client.get("/api/v1/readers/" + "0" * 8 + "-0000-0000-0000-" + "0" * 12).status_code
        == 404
    )


def reply(statement: Any) -> str:
    return json.dumps(
        {
            "period_start": "2026-10-01",
            "period_end": "2026-10-31",
            "opening_balance": str(statement.opening),
            "closing_balance": str(statement.closing),
            "account_last4": "1234",
            "lines": [
                {
                    "date": r["txn"].day.isoformat(),
                    "narration": r["txn"].narration,
                    "amount": str(r["txn"].debit or r["txn"].credit),
                    "direction": "debit" if r["txn"].debit else "credit",
                    "balance": str(r["balance"]),
                }
                for r in statement.rows
            ],
        }
    )


class FakeAi:
    def __init__(self, text: str) -> None:
        self.text, self.calls = text, []

    def complete(self, system: str, user: str, model: str) -> Completion:
        self.calls.append(user)
        if self.text == "ERROR":
            raise AiError("down")
        return Completion(self.text, 100, 50)


def test_ai_reading_is_off_by_default_and_never_auto_posts(
    owner_client: Any, hdfc: Any, settings: Any, monkeypatch: Any
) -> None:
    from pfm.ingestion.application import readers

    settings.CELERY_TASK_ALWAYS_EAGER = True
    monkeypatch.setattr(readers, "builtins", lambda: [])

    def file() -> SimpleUploadedFile:
        return SimpleUploadedFile(
            "m.pdf", gen.render_pdf(gen.statement(KEY)), content_type="application/pdf"
        )

    off = owner_client.post(
        "/api/v1/imports", {"file": file(), "account_id": hdfc["id"]}, format="multipart"
    ).json()["import"]
    assert off["review_reasons"] == ["format_unrecognised"]
    state = owner_client.get("/api/v1/ai-reading").json()
    assert state == {
        "enabled": False,
        "provider": "anthropic",
        "base_url": None,
        "model": "",
        "key_set": False,
    }
    assert (
        owner_client.put(
            "/api/v1/ai-reading",
            {"enabled": True, "provider": "anthropic", "model": "m"},
            format="json",
        ).status_code
        == 422
    )
    put = owner_client.put(
        "/api/v1/ai-reading",
        {"enabled": True, "provider": "anthropic", "model": "m", "api_key": "sk-test-key"},
        format="json",
    )
    assert (
        put.status_code == 200 and "sk-test" not in put.content.decode() and put.json()["key_set"]
    )
    fake = FakeAi(reply(gen.statement(KEY)))
    ai_reading.set_reader_factory(lambda row, secret: fake)
    try:
        from pfm.ingestion.application import posting

        again = posting.rerun(
            __import__("uuid").UUID(off["id"]),
            __import__("pfm.audit.application.services", fromlist=["SYSTEM"]).SYSTEM,
        )
    finally:
        ai_reading.set_reader_factory(None)
    assert again.read_by == "ai" and again.state == "needs_review"
    reasons = set(again.review_items.filter(state="open").values_list("reason", flat=True))
    assert reasons == {"ai_read_review"}
    assert (
        "XXXXXXXX1234" in fake.calls[0] and "TEST HOLDER ONE" not in fake.calls[0]
    )  # redacted first
    assert again.auto_posted is False and again.reader_kind == "ai"
    assert owner_client.delete("/api/v1/ai-reading").status_code == 204


def test_ai_garbage_is_refused_not_repaired(
    owner_client: Any, hdfc: Any, settings: Any, monkeypatch: Any
) -> None:
    from pfm.audit.application.services import SYSTEM
    from pfm.ingestion.application import posting, readers

    settings.CELERY_TASK_ALWAYS_EAGER = True
    monkeypatch.setattr(readers, "builtins", lambda: [])
    owner_client.put(
        "/api/v1/ai-reading",
        {"enabled": True, "provider": "anthropic", "model": "m", "api_key": "sk-x"},
        format="json",
    )
    for text in ("not json at all", "ERROR", '{"lines": [{"amount": "x"}]}'):
        file = SimpleUploadedFile(
            f"{abs(hash(text))}.pdf",
            gen.render_pdf(gen.statement(KEY)) + text.encode(),
            content_type="application/pdf",
        )
        created = owner_client.post(
            "/api/v1/imports", {"file": file, "account_id": hdfc["id"]}, format="multipart"
        ).json()["import"]
        ai_reading.set_reader_factory(lambda row, secret, t=text: FakeAi(t))
        try:
            out = posting.rerun(__import__("uuid").UUID(created["id"]), SYSTEM)
        finally:
            ai_reading.set_reader_factory(None)
        assert out.state == "needs_review" and out.read_by == "reader"


def test_ai_provider_adapters_and_parse() -> None:
    def anthropic(request: httpx.Request) -> httpx.Response:
        assert request.headers["x-api-key"] == "k"
        return httpx.Response(
            200,
            json={"content": [{"text": "hi"}], "usage": {"input_tokens": 3, "output_tokens": 4}},
        )

    out = AnthropicReader("k", httpx.Client(transport=httpx.MockTransport(anthropic))).complete(
        "s", "u", "m"
    )
    assert (out.text, out.input_tokens, out.output_tokens) == ("hi", 3, 4)
    oa = httpx.MockTransport(
        lambda r: httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "yo"}}],
                "usage": {"prompt_tokens": 1, "completion_tokens": 2},
            },
        )
    )
    assert (
        OpenAiCompatibleReader("k", "http://local/v1/", httpx.Client(transport=oa))
        .complete("s", "u", "m")
        .text
        == "yo"
    )
    bad = httpx.MockTransport(lambda r: httpx.Response(500))
    for adapter in (
        AnthropicReader("k", httpx.Client(transport=bad)),
        OpenAiCompatibleReader("k", "http://x", httpx.Client(transport=bad)),
    ):
        with pytest.raises(AiError):
            adapter.complete("s", "u", "m")


def test_gmail_and_graph_adapters() -> None:
    raw = gen.alert_eml(gen.alert_text())
    import base64

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "token" in url:
            return httpx.Response(200, json={"access_token": "at"})
        assert request.headers["authorization"] == "Bearer at"
        if url.endswith("$value"):
            return httpx.Response(200, content=raw)
        if "/messages/" in url:
            return httpx.Response(200, json={"raw": base64.urlsafe_b64encode(raw).decode()})
        return httpx.Response(200, json={"messages": [{"id": "g1"}], "value": [{"id": "o1"}]})

    from pfm.ingestion.infrastructure.mail.port import MailError, MailQuery

    q = MailQuery(("a@b.test",), dt.date(2026, 10, 1), ("Statements",))
    gmail = GmailClient("rt", "cid", "cs", httpx.Client(transport=httpx.MockTransport(handler)))
    refs = gmail.list_messages(q)
    assert refs[0].message_id == "g1" and "HDFC" in gmail.fetch(refs[0]).raw.decode()
    graph = GraphClient("rt", "cid", "cs", httpx.Client(transport=httpx.MockTransport(handler)))
    refs = graph.list_messages(q)
    assert refs[0].message_id == "o1" and graph.fetch(refs[0]).ref.sender == "alerts@hdfcbank.test"
    expired = httpx.MockTransport(lambda r: httpx.Response(400))
    with pytest.raises(MailError) as err:
        GmailClient("rt", "c", "s", httpx.Client(transport=expired)).list_messages(q)
    assert err.value.reconnect
    refused = httpx.MockTransport(
        lambda r: (
            httpx.Response(200, json={"access_token": "x"})
            if "token" in str(r.url)
            else httpx.Response(403)
        )
    )
    with pytest.raises(MailError):
        GraphClient("rt", "c", "s", httpx.Client(transport=refused)).list_messages(q)
    broken = httpx.MockTransport(
        lambda r: (
            httpx.Response(200, json={"access_token": "x"})
            if "token" in str(r.url)
            else httpx.Response(500)
        )
    )
    with pytest.raises(MailError):
        GraphClient("rt", "c", "s", httpx.Client(transport=broken)).list_messages(q)


def test_imap_adapter_is_read_only_and_maps_errors() -> None:
    import imaplib

    from pfm.ingestion.infrastructure.mail.imap import ImapClient
    from pfm.ingestion.infrastructure.mail.port import MailError, MailQuery

    raw = gen.alert_eml(gen.alert_text())
    calls: list[Any] = []

    class Conn:
        def login(self, u: str, p: str) -> None:
            calls.append("login")

        def select(self, folder: str, readonly: bool = False) -> None:
            calls.append(("select", readonly))

        def search(self, *a: Any) -> Any:
            return "OK", [b"1 2"]

        def fetch(self, num: str, what: str) -> Any:
            calls.append(what)
            return "OK", [(b"1", raw)]

        def logout(self) -> None:
            calls.append("logout")

    client = ImapClient("h", 993, "u", "pw", lambda h, p: Conn())
    refs = client.list_messages(MailQuery(("a@b.test",), dt.date(2026, 10, 1)))
    assert [r.message_id for r in refs] == ["INBOX:1", "INBOX:2"]
    item = client.fetch(refs[0])
    assert (
        item.ref.sender == "alerts@hdfcbank.test"
        and ("select", True) in calls
        and "(BODY.PEEK[])" in calls
    )

    def refuse(h: str, p: int) -> Any:
        raise imaplib.IMAP4.error("bad")

    with pytest.raises(MailError) as err:
        ImapClient("h", 993, "u", "pw", refuse).list_messages(
            MailQuery(("a@b.test",), dt.date(2026, 10, 1))
        )
    assert err.value.reconnect

    def down(h: str, p: int) -> Any:
        raise OSError("down")

    with pytest.raises(MailError) as err2:
        ImapClient("h", 993, "u", "pw", down).fetch(refs[0])
    assert not err2.value.reconnect

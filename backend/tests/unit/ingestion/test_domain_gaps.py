"""Edge branches of the engine, the mail adapters, the loader and the layout reader."""

from __future__ import annotations

import datetime as dt
import imaplib
from decimal import Decimal
from email.message import EmailMessage
from typing import Any

import httpx
import pytest

from pfm.documents.application import layout as vault_layout
from pfm.ingestion import mcp_server
from pfm.ingestion.domain import engine
from pfm.ingestion.domain.layout import Layout, Line, Word
from pfm.ingestion.infrastructure.mail import imap as imap_mod
from pfm.ingestion.infrastructure.mail import rest
from pfm.ingestion.infrastructure.mail.port import MailError, MailQuery, parse_message
from pfm.ingestion.infrastructure.reference import loader
from tests.unit.ingestion.samples import gen

D = Decimal


def definition(
    table: dict[str, Any] | None = None,
    fields: dict[str, Any] | None = None,
    amount: dict[str, Any] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "key": "t.x",
        "name": "t",
        "statement_type": "bank_account",
        "input": "pdf",
        "detect": {"min_score": 10, "markers": [{"pattern": "BANK", "weight": 10}]},
        "fields": fields or {},
        "table": table
        or {
            "mode": "line_regex",
            "line_regex": r"^(?P<date>\d{2}/\d{2}/\d{4}) (?P<narration>.+?) (?P<amount>\S+)$",
        },
        "conventions": {
            "date_formats": ["DD/MM/YYYY"],
            "amount": amount or {"thousands": ",", "decimal": ".", "negative": "minus"},
            **extra,
        },
    }


def lay(*texts: str, pages: tuple[int, ...] | None = None) -> Layout:
    return Layout(
        "pdf", tuple(Line(t, page=(pages[i] if pages else 1)) for i, t in enumerate(texts))
    )


def test_dates_and_amounts_edge_cases() -> None:
    assert engine.parse_date("2026-10-02", ["DD/MM/YYYY"]) == (dt.date(2026, 10, 2), False)
    assert engine.parse_date("2026-10-02 00:00:00", ["DD/MM/YYYY"]) == (dt.date(2026, 10, 2), False)
    assert engine.parse_date("2026-13-45", ["DD/MM/YYYY"]) == (None, False)
    assert engine.parse_date("5 Foo 2026", ["DD MMM YYYY"]) == (None, False)
    plain = {"thousands": "", "decimal": ".", "negative": "minus"}
    assert engine.parse_amount("1234.50", plain) == (D("1234.50"), None)
    assert engine.parse_amount("5-", {"thousands": ",", "decimal": "."}) == (D("5"), "minus")
    assert (
        engine._direction("minus", True) == "credit"
        and engine._direction("minus", False) == "debit"
    )
    assert engine._direction(None, False) is None


def test_regions_context_and_field_types() -> None:
    d = definition(
        fields={
            "closing_balance": {
                "pattern": r"Closing (?P<value>[\d.]+)",
                "type": "amount",
                "region": "footer",
            },
            "account_number": {
                "pattern": r"No (?P<value>[\d ]+)",
                "type": "digits",
                "after": "HEADER",
                "before": "END",
            },
            "holder_name": {"pattern": "Holder", "type": "text", "next_line": True},
            "account_last4": {
                "pattern": r"Ref (?P<value>\d+)",
                "type": "last4",
                "occurrence": "last",
            },
        }
    )
    d["detect"]["markers"] = [
        {"pattern": "BANK", "weight": 20},
        {"pattern": "Ref", "weight": 5, "after": "BANK", "before": "NOWHERE"},
        {"pattern": "FORBIDDEN", "weight": 50, "negate": True},
    ]
    layout = lay(
        "BANK",
        "HEADER",
        "No 1234 5678",
        "END",
        "Holder",
        "TEST NAME",
        "Ref 11112222",
        "Ref 33334444",
        "Closing 99.50",
    )
    out = engine.run(d, layout)
    assert out.fields["closing_balance"] == D("99.50")
    assert out.fields["account_number"] == "12345678"
    assert out.fields["holder_name"] == "TEST NAME"
    assert out.fields["account_last4"] == "4444"
    assert engine.detect_score(d, layout) == 25
    assert engine.detect_score(d, lay("BANK", "FORBIDDEN")) == 20 - 50 + 0
    missing = engine.run(
        definition(
            fields={
                "holder_name": {"pattern": "Holder", "type": "text", "next_line": True},
                "closing_balance": {"pattern": "zzz", "type": "amount", "after": "never"},
            }
        ),
        lay("BANK", "Holder"),
    )
    assert missing.fields == {"holder_name": None, "closing_balance": None}
    assert engine._convert({"type": "digits"}, "abc", definition()) is None
    assert engine._convert({"type": "last4"}, "12", definition()) is None


def test_regex_rows_unreadable_signed_and_continued() -> None:
    d = definition(
        table={
            "mode": "line_regex",
            "line_regex": (
                r"^(?P<date>\S+) (?P<narration>.+?) (?P<amount>\S+)(?: (?P<drcr>Dr|Cr))?$"
            ),
            "continuation": {"when": r"^  ", "join_with": " / "},
        },
        amount={
            "thousands": ",",
            "decimal": ".",
            "negative": "debit_credit_flag",
            "debit_marker": "Dr",
            "credit_marker": "Cr",
        },
    )
    out = engine.run(
        d,
        lay(
            "01/10/2026 SHOP 10.00 Dr",
            "  second part",
            "02/10/2026 PAY 5.00 Cr",
            "xx/10/2026 BAD 1.00 Dr",
            "03/10/2026 NOAMT abc Dr",
            "03/10/2026 ODD 7.00",
        ),
    )
    assert [(r.direction, r.amount) for r in out.lines[:2]] == [
        ("debit", D("10.00")),
        ("credit", D("5.00")),
    ]
    assert out.lines[0].narration == "SHOP / second part"
    assert any(p.startswith("unreadable_date") for p in out.problems)
    assert any(p.startswith("unreadable_amount") for p in out.problems)
    assert any(p.startswith("direction_unknown") for p in out.problems)
    owed = definition()
    owed["conventions"]["balance_sign"] = "owed_positive"
    row = engine.run(owed, lay("01/10/2026 REFUND -10.00")).lines[0]
    assert row.direction == "credit"  # on a card, minus reduces what is owed


def test_columns_continuation_and_unread_rows() -> None:
    def w(text: str, x: float, y: float) -> Word:
        return Word(text, x, y, x + 0.05, y + 0.01, 1)

    table = {
        "mode": "columns",
        "row_starts_when": r"^\d",
        "columns": [
            {"role": "date", "x0": 0.0, "x1": 0.2},
            {"role": "narration", "x0": 0.2, "x1": 0.6},
            {"role": "debit", "x0": 0.6, "x1": 0.8},
            {"role": "credit", "x0": 0.8, "x1": 1.0},
        ],
    }
    d = definition(table=table)
    lines = (
        Line("a", page=1),  # no words: ignored
        Line(
            "01/10/2026 SHOP 10.00",
            page=1,
            words=(w("01/10/2026", 0.0, 0.1), w("SHOP", 0.3, 0.1), w("10.00", 0.65, 0.1)),
        ),
        Line("more", page=1, words=(w("MORE", 0.3, 0.2),)),
        Line("zz", page=1, words=(w("junk", 0.05, 0.3),)),
        Line("02/10/2026 X", page=1, words=(w("02/10/2026", 0.0, 0.4), w("X", 0.3, 0.4))),
        Line("far", page=1, words=(w("OFFPAGE", 1.2, 0.5),)),
    )
    out = engine.run(d, Layout("pdf", lines))
    assert out.lines[0].narration == "SHOP MORE"
    assert any(p.startswith("unread_line") for p in out.problems)
    assert any(p.startswith("unreadable_amount") for p in out.problems)


def test_sheet_blank_rows_and_bad_dates() -> None:
    from pfm.ingestion.domain.layout import layout_from_rows

    d = gen.sheet_definition()
    rows = [
        ["Txn Date", "Description", "Withdrawal", "Deposit", "Balance"],
        ["", "just a note", "", "", ""],
        ["bad", "x", "5.00", "", ""],
    ]
    out = engine.run(d, layout_from_rows(rows))
    assert len(out.lines) == 1 and any(p.startswith("unreadable_date") for p in out.problems)


def test_direction_inference_needs_an_exact_balance() -> None:
    out = engine.Extraction(
        "k",
        fields={"opening_balance": D(100)},
        lines=[
            engine.ParsedLine(1, None, False, "a", D(10), None, D(95)),
            engine.ParsedLine(2, None, False, "b", D(5), None, D(100)),
        ],
    )
    engine._infer_directions(definition(), out)
    assert out.lines[0].direction is None and out.lines[1].direction == "credit"


def test_alert_reader_without_a_direction_or_amount() -> None:
    d = gen.alert_definition()
    got = engine.read_alert(d, Layout("email", (Line("hello"),)))
    assert got["direction"] is None and got["amount"] is None
    del d["alert"]["direction"]
    assert engine.read_alert(d, Layout("email", (Line("hello"),)))["direction"] is None


# ---- mail adapters


def test_parse_message_odd_headers_and_parts() -> None:
    msg = EmailMessage()
    msg["From"] = "Bank <Alerts@Bank.Test>"
    msg["Date"] = "not a date"
    msg.set_content("hello body")
    msg.add_attachment(b"%PDF-1.4 a", maintype="application", subtype="pdf", filename="s.pdf")
    msg.add_attachment(b"", maintype="application", subtype="pdf", filename="empty.pdf")
    msg.add_attachment(b"binary", maintype="image", subtype="png")
    item = parse_message(msg.as_bytes(), "id1")
    assert item.ref.sender == "alerts@bank.test" and item.ref.received_at.tzinfo is not None
    assert [a.filename for a in item.attachments] == ["s.pdf"] and "hello body" in item.body_text
    naive = EmailMessage()
    naive["From"] = "a@b.test"
    naive["Date"] = "Mon, 05 Oct 2026 10:00:00 -0000"
    naive.set_content("x")
    assert parse_message(naive.as_bytes(), "id2").ref.received_at.tzinfo is not None


def test_imap_helpers(monkeypatch: pytest.MonkeyPatch) -> None:
    made: list[tuple[str, int]] = []
    monkeypatch.setattr(
        imaplib, "IMAP4_SSL", lambda host, port, ssl_context: made.append((host, port)) or "conn"
    )
    assert imap_mod._tls("h", 993) == "conn" and made == [("h", 993)]

    class Conn:
        def __init__(self, ok: bool) -> None:
            self.ok = ok

        def login(self, *a: Any) -> None: ...
        def select(self, *a: Any, **k: Any) -> None: ...
        def search(self, *a: Any) -> Any:
            return ("NO", []) if not self.ok else ("OK", [None])

        def fetch(self, *a: Any) -> Any:
            return ("NO", [])

        def logout(self) -> None: ...

    q = MailQuery(("a@b.test",), dt.date(2026, 10, 1))
    assert imap_mod.ImapClient("h", 1, "u", "p", lambda h, p: Conn(False)).list_messages(q) == []
    assert imap_mod.ImapClient("h", 1, "u", "p", lambda h, p: Conn(True)).list_messages(q) == []
    with pytest.raises(MailError, match="could not be fetched"):
        imap_mod.ImapClient("h", 1, "u", "p", lambda h, p: Conn(True)).fetch(
            __import__("pfm.ingestion.infrastructure.mail.port", fromlist=["x"]).MessageRef(
                "INBOX:1", "a", dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
            )
        )


def test_rest_provider_failures() -> None:
    q = MailQuery(("a@b.test",), dt.date(2026, 10, 1))
    down = httpx.MockTransport(lambda r: httpx.Response(500))
    with pytest.raises(MailError, match="failed"):
        rest.GmailClient("rt", "c", "s", httpx.Client(transport=down)).list_messages(q)
    ok = httpx.MockTransport(
        lambda r: (
            httpx.Response(200, json={"access_token": "t"})
            if "token" in str(r.url)
            else httpx.Response(200, json={"messages": []})
        )
    )
    assert rest.GmailClient("rt", "c", "s", httpx.Client(transport=ok)).list_messages(q) == []


# ---- loader, MCP adapter, layout


def test_loader_refuses_a_duplicate_key(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    import json

    one = {
        "version": 1,
        "dataset_version": "t",
        "definition": gen.definition("hdfc.bank_account.pdf"),
    }
    (tmp_path / "a.json").write_text(json.dumps(one))
    (tmp_path / "b.json").write_text(json.dumps(one))
    monkeypatch.setattr(loader, "READERS_DIR", tmp_path)
    loader.load_all.cache_clear()
    try:
        with pytest.raises(ValueError, match="Duplicate"):
            loader.load_all()
    finally:
        monkeypatch.undo()
        loader.load_all.cache_clear()
    assert len(loader.load_all()) >= 9


def test_mcp_adapter_builds_its_client_and_passes_reader_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("ASSISTANT_TOKEN", "tsa_x")
    monkeypatch.setenv("TRUESTEAD_API_URL", "http://api.test/v1")
    client = mcp_server._client()
    assert (
        str(client.base_url).startswith("http://api.test/v1")
        and client.headers["authorization"] == "Bearer tsa_x"
    )
    client.close()
    sent: list[dict[str, Any]] = []
    monkeypatch.setattr(
        mcp_server, "call", lambda method, path, body=None, key=None: sent.append(body or {}) or {}
    )
    mcp_server.validate_reader({"k": 1}, ["i"], "r1")
    mcp_server.validate_reader({"k": 1}, ["i"])
    mcp_server.submit_reader({"k": 1}, ["i"], "r1")
    assert (
        sent[0]["reader_id"] == "r1" and "reader_id" not in sent[1] and sent[2]["reader_id"] == "r1"
    )


def test_layout_gaps_in_columns_xls_and_locked_pdfs(f09: dict[str, bytes]) -> None:
    class Text:
        def __init__(self) -> None:
            self.chars = [("A", (0, 0, 5, 10)), ("B", (5, 0, 10, 10)), ("C", (200, 0, 205, 10))]

        def count_chars(self) -> int:
            return len(self.chars)

        def get_text_range(self, i: int, n: int) -> str:
            return self.chars[i][0]

        def get_charbox(self, i: int) -> tuple[float, float, float, float]:
            return self.chars[i][1]

    class Page:
        def get_size(self) -> tuple[float, float]:
            return 300.0, 100.0

        def get_textpage(self) -> Text:
            return Text()

    words = vault_layout._pdf_words(Page(), 1)  # type: ignore[arg-type]
    assert [w.text for w in words] == ["AB", "C"]
    xls = vault_layout.layout_of_bytes("application/vnd.ms-excel", f09["sheet.xls"])
    assert xls.kind == "sheet" and xls.rows
    with pytest.raises(vault_layout.Locked):
        vault_layout.layout_of_bytes("application/pdf", f09["locked.pdf"])

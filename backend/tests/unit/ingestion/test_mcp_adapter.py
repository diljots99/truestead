from __future__ import annotations

from typing import Any

import httpx
import pytest

from pfm.ingestion import mcp_server


def test_every_tool_is_one_rest_call(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[str, str, Any, dict[str, str]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.method, request.url.path, request.content, dict(request.headers)))
        return httpx.Response(200, json={"ok": True})

    transport = httpx.MockTransport(handler)
    monkeypatch.setenv("ASSISTANT_TOKEN", "tsa_x")
    monkeypatch.setenv("TRUESTEAD_API_URL", "http://api.test/api/v1")
    monkeypatch.setattr(
        mcp_server,
        "_client",
        lambda: httpx.Client(
            base_url="http://api.test/api/v1",
            headers={"Authorization": "Bearer tsa_x"},
            transport=transport,
        ),
    )
    assert mcp_server.get_reader_schema() == {"ok": True}
    mcp_server.list_review_statements()
    mcp_server.get_statement_layout("i1")
    mcp_server.list_readers()
    mcp_server.get_reader("r1")
    mcp_server.validate_reader({"k": 1}, ["i1"], "r1")
    mcp_server.submit_reader({"k": 1}, ["i1"], None, "n")
    mcp_server.rerun_import("i1")
    paths = [(m, p) for m, p, *_ in seen]
    assert paths == [
        ("GET", "/api/v1/reader-schema"),
        ("GET", "/api/v1/assistant/review-statements"),
        ("GET", "/api/v1/assistant/review-statements/i1/text"),
        ("GET", "/api/v1/assistant/readers"),
        ("GET", "/api/v1/assistant/readers/r1"),
        ("POST", "/api/v1/assistant/readers/validate"),
        ("POST", "/api/v1/assistant/readers/submit"),
        ("POST", "/api/v1/assistant/imports/i1/rerun"),
    ]
    assert all(h.get("authorization") == "Bearer tsa_x" for *_, h in seen)
    assert seen[6][3].get("idempotency-key")


def test_errors_are_returned_as_problems(monkeypatch: pytest.MonkeyPatch) -> None:
    transport = httpx.MockTransport(
        lambda r: httpx.Response(403, json={"code": "scope_not_granted"})
    )
    monkeypatch.setattr(
        mcp_server, "_client", lambda: httpx.Client(base_url="http://x", transport=transport)
    )
    out = mcp_server.list_readers()
    assert out["error"] and out["status"] == 403 and out["problem"]["code"] == "scope_not_granted"
    empty = httpx.MockTransport(lambda r: httpx.Response(204))
    monkeypatch.setattr(
        mcp_server, "_client", lambda: httpx.Client(base_url="http://x", transport=empty)
    )
    assert mcp_server.list_readers() == {}


def test_server_lists_the_tools() -> None:
    import asyncio

    tools = asyncio.run(mcp_server.server.list_tools())
    names = {t.name for t in tools}
    assert {"get_reader_schema", "submit_reader", "validate_reader", "rerun_import"} <= names
    assert "post_import" not in names and len(names) == 8

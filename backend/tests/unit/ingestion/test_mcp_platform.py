"""The platform MCP connector: search finds operations, execute calls the API."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from pfm.ingestion import mcp_platform as mp

SPEC = {
    "paths": {
        "/api/v1/people": {
            "get": {"summary": "List people", "tags": ["people"], "operationId": "people_list"},
            "post": {
                "summary": "Add a person",
                "description": "Adds someone to the household.",
                "tags": ["people"],
                "parameters": [{"name": "x", "in": "query"}],
                "requestBody": {
                    "content": {
                        "application/json": {
                            "schema": {"$ref": "#/components/schemas/PersonRequest"}
                        }
                    }
                },
            },
            "parameters": [],
        },
        "/api/v1/loans": {"get": {"operationId": "loans_list", "tags": ["loans"]}},
        "/other": {"head": {"summary": "ignored"}},
    },
    "components": {
        "schemas": {
            "PersonRequest": {
                "required": ["display_name"],
                "properties": {
                    "display_name": {"type": "string"},
                    "link": {"$ref": "#/components/schemas/Missing"},
                },
            }
        }
    },
}


@pytest.fixture(autouse=True)
def fake_api(monkeypatch: pytest.MonkeyPatch) -> list[httpx.Request]:
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        path = request.url.path
        if path == "/api/v1/schema":
            return httpx.Response(200, json=SPEC)
        if path == "/api/v1/people" and request.method == "GET":
            return httpx.Response(200, json={"results": []})
        if path == "/api/v1/people":
            return httpx.Response(201, json={"id": "p1"})
        if path == "/api/v1/big":
            return httpx.Response(200, text="x" * (mp.MAX_RESPONSE_CHARS + 1))
        if path == "/api/v1/empty":
            return httpx.Response(204)
        return httpx.Response(403, json={"title": "No"})

    monkeypatch.setenv("TRUESTEAD_TOKEN", "tsa_abc.def")
    monkeypatch.setattr(
        mp,
        "_client",
        lambda: httpx.Client(
            base_url="http://api.test/api/v1",
            headers={"Authorization": "Bearer tsa_abc.def"},
            transport=httpx.MockTransport(handler),
        ),
    )
    mp._spec_cache.clear()
    return sent


def test_search_ranks_operations_and_shows_body_fields() -> None:
    result = mp.search("add person")
    top = result["results"][0]
    assert (top["method"], top["path"]) == ("POST", "/people")
    assert top["body"] == [
        {"name": "display_name", "type": "string", "required": True},
        {"name": "link", "type": "object", "required": False},
    ]
    assert result["matches"] == 1


def test_search_needs_words_and_finds_nothing_gracefully() -> None:
    assert mp.search("  ")["error"] is True
    assert mp.search("zzzz")["results"] == []
    assert len(mp.search("people", limit=1)["results"]) == 1


def test_the_spec_is_fetched_once(fake_api: list[httpx.Request]) -> None:
    mp.search("people")
    mp.search("loans")
    assert [r.url.path for r in fake_api].count("/api/v1/schema") == 1


def test_execute_reads_and_writes_with_an_idempotency_key(fake_api: list[httpx.Request]) -> None:
    assert mp.execute("get", "/api/v1/people")["body"] == {"results": []}
    created = mp.execute("POST", "/people", body={"display_name": "A"}, query={"x": 1})
    assert created == {"status": 201, "body": {"id": "p1"}}
    get, post = fake_api
    assert "idempotency-key" not in get.headers
    assert len(post.headers["idempotency-key"]) == 36
    assert json.loads(post.content) == {"display_name": "A"} and post.url.params["x"] == "1"


def test_execute_reports_refusals_and_odd_answers() -> None:
    refused = mp.execute("GET", "/nope")
    assert refused == {"error": True, "status": 403, "problem": {"title": "No"}}
    assert mp.execute("GET", "/empty") == {"status": 204, "body": {}}
    big = mp.execute("GET", "/big")
    assert big["truncated"] is True and len(big["start"]) == 2000


@pytest.mark.parametrize(
    "path",
    ["people", "//evil.test/x", "/a/../b", "https://evil.test/", "/p?x=1", "/p#f", "/a\\b"],
)
def test_execute_refuses_paths_outside_the_api(path: str) -> None:
    assert mp.execute("GET", path)["error"] is True


def test_execute_refuses_unknown_methods() -> None:
    assert "must be one of" in mp.execute("TRACE", "/people")["problem"]


def test_the_client_uses_the_token_and_base_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.undo()
    monkeypatch.setenv("TRUESTEAD_TOKEN", "tsa_x.y")
    monkeypatch.setenv("TRUESTEAD_API_URL", "http://example.test/api/v1/")
    client: Any = mp._client()
    assert client.headers["authorization"] == "Bearer tsa_x.y"
    assert str(client.base_url) == "http://example.test/api/v1/"

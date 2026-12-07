"""The platform MCP connector: two tools, `search` and `execute`, for the owner's own AI client.

`search` finds operations in the platform's OpenAPI description; `execute` calls one. There is no
business logic here: every call goes to the platform's REST API with the owner's access token, so
authorisation, scopes, row-level security, validation and audit all happen in the API. A token with
`platform:read` can only read; `platform:write` also allows changes. Run it with

    python -m pfm.ingestion.mcp_platform        (env: TRUESTEAD_API_URL, TRUESTEAD_TOKEN)

By default it speaks MCP over stdio, which is what a desktop AI client starts as a local command.
Set MCP_TRANSPORT=streamable-http to serve it over the network instead. It does not import Django.
"""

from __future__ import annotations

import json
import os
import re
import uuid
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer

server = MCPServer("truestead-platform")

API_PREFIX = "/api/v1"
METHODS = ("GET", "POST", "PUT", "PATCH", "DELETE")
MAX_RESPONSE_CHARS = 60_000
_spec_cache: dict[str, Any] = {}


def _base_url() -> str:
    return os.environ.get("TRUESTEAD_API_URL", "http://localhost:8000/api/v1").rstrip("/")


def _client() -> httpx.Client:
    return httpx.Client(
        base_url=_base_url(),
        headers={"Authorization": f"Bearer {os.environ['TRUESTEAD_TOKEN']}"},
        timeout=60,
    )


def clean_path(path: str) -> str:
    """A path inside the API, without the /api/v1 prefix. Anything else is refused."""
    path = path.strip()
    if path.startswith(API_PREFIX + "/"):
        path = path[len(API_PREFIX) :]
    if (
        not path.startswith("/")
        or path.startswith("//")
        or ".." in path
        or "://" in path
        or "?" in path
        or "#" in path
        or "\\" in path
    ):
        raise ValueError("Give a path inside the API, like /people (put query values in `query`).")
    return path


def _send(
    method: str,
    path: str,
    *,
    query: dict[str, Any] | None = None,
    body: dict[str, Any] | None = None,
) -> httpx.Response:
    headers = {"Idempotency-Key": str(uuid.uuid4())} if method != "GET" else {}
    with _client() as client:
        return client.request(method, path, params=query, json=body, headers=headers)


def _spec() -> dict[str, Any]:
    if not _spec_cache:
        response = _send("GET", "/schema", query={"format": "json"})
        response.raise_for_status()
        _spec_cache.update(response.json())
    return _spec_cache


def _resolve(spec: dict[str, Any], schema: dict[str, Any]) -> dict[str, Any]:
    ref = schema.get("$ref")
    if isinstance(ref, str):
        name = ref.rsplit("/", 1)[-1]
        return dict(spec.get("components", {}).get("schemas", {}).get(name, {}))
    return schema


def _body_fields(spec: dict[str, Any], operation: dict[str, Any]) -> list[dict[str, Any]]:
    content = operation.get("requestBody", {}).get("content", {})
    schema = _resolve(spec, content.get("application/json", {}).get("schema", {}))
    required = set(schema.get("required", []))
    return [
        {
            "name": name,
            "type": _resolve(spec, prop).get("type", "object"),
            "required": name in required,
        }
        for name, prop in schema.get("properties", {}).items()
    ]


def operations(spec: dict[str, Any]) -> list[dict[str, Any]]:
    found = []
    for raw_path, item in spec.get("paths", {}).items():
        for method, operation in item.items():
            if method.upper() not in METHODS:
                continue
            found.append(
                {
                    "method": method.upper(),
                    "path": raw_path[len(API_PREFIX) :]
                    if raw_path.startswith(API_PREFIX)
                    else raw_path,
                    "summary": operation.get("summary") or operation.get("operationId", ""),
                    "description": (operation.get("description") or "")[:300],
                    "tags": operation.get("tags", []),
                    "parameters": [
                        {"name": p["name"], "in": p["in"], "required": p.get("required", False)}
                        for p in operation.get("parameters", [])
                    ],
                    "body": _body_fields(spec, operation),
                }
            )
    return found


def _score(op: dict[str, Any], terms: list[str]) -> int:
    fields = (
        (op["path"], 3),
        (op["summary"], 3),
        (" ".join(op["tags"]), 2),
        (op["description"], 1),
    )
    return sum(weight for term in terms for text, weight in fields if term in text.lower())


@server.tool()
def search(query: str, limit: int = 8) -> Any:
    """Find the platform's operations by what they do (for example "add expense", "net worth",
    "loans", "list accounts"). Returns the method, path, parameters and body fields of the best
    matches. Use `execute` to call one. Search first when you do not know the exact path."""
    terms = [t for t in re.split(r"\W+", query.lower()) if t]
    if not terms:
        return {"error": True, "problem": "Give some words to search for."}
    scored = [(op, _score(op, terms)) for op in operations(_spec())]
    best = sorted((s for s in scored if s[1] > 0), key=lambda s: (-s[1], s[0]["path"]))
    return {"results": [op for op, _ in best[: max(1, min(limit, 25))]], "matches": len(best)}


@server.tool()
def execute(
    method: str,
    path: str,
    query: dict[str, Any] | None = None,
    body: dict[str, Any] | None = None,
) -> Any:
    """Call one platform operation as the owner. `method` is GET, POST, PUT, PATCH or DELETE;
    `path` is inside the API (like /people or /financial-accounts); `query` and `body` are the
    parameters and JSON body that `search` showed. Changes only work if the owner's token allows
    writing. BEFORE any POST, PUT, PATCH or DELETE, tell the user exactly what will change and wait
    for their yes: nothing here is guidance, it changes their real records. The platform refuses
    invalid or unauthorised calls with a problem description; show it rather than retrying blindly.
    """
    method = method.upper()
    if method not in METHODS:
        return {"error": True, "problem": f"The method must be one of {', '.join(METHODS)}."}
    try:
        path = clean_path(path)
    except ValueError as problem:
        return {"error": True, "problem": str(problem)}
    response = _send(method, path, query=query, body=body)
    text = response.text
    if len(text) > MAX_RESPONSE_CHARS:
        return {
            "status": response.status_code,
            "truncated": True,
            "problem": "The answer is too long. Add filters or a smaller limit to `query`.",
            "start": text[:2000],
        }
    data: Any = json.loads(text) if text else {}
    if response.status_code >= 400:
        return {"error": True, "status": response.status_code, "problem": data}
    return {"status": response.status_code, "body": data}


def main() -> None:  # pragma: no cover  (starts the server)
    if os.environ.get("MCP_TRANSPORT") == "streamable-http":
        server.run(transport="streamable-http")
    else:
        server.run()


if __name__ == "__main__":  # pragma: no cover
    main()

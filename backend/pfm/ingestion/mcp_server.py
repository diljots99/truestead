"""The assistant-mcp adapter (a separate process; contracts/assistant-connector.md).

No business logic: every tool is one call to the platform's own REST API with the caller's grant
token. Authorisation, scope checks, redaction and audit all happen in the API. Run it with

    python -m pfm.ingestion.mcp_server        (env: TRUESTEAD_API_URL, ASSISTANT_TOKEN)

The adapter does not import Django, so it can run in a small container of its own.
"""

from __future__ import annotations

import os
import uuid
from typing import Any

import httpx
from mcp.server.mcpserver import MCPServer

server = MCPServer("truestead-readers")


def _client() -> httpx.Client:
    return httpx.Client(
        base_url=os.environ.get("TRUESTEAD_API_URL", "http://localhost:8000/api/v1"),
        headers={"Authorization": f"Bearer {os.environ['ASSISTANT_TOKEN']}"},
        timeout=60,
    )


def call(
    method: str, path: str, body: dict[str, Any] | None = None, *, key: str | None = None
) -> Any:
    headers = {"Idempotency-Key": key} if key else {}
    with _client() as client:
        response = client.request(method, path, json=body, headers=headers)
    data = response.json() if response.content else {}
    if response.status_code >= 400:
        return {"error": True, "status": response.status_code, "problem": data}
    return data


@server.tool()
def get_reader_schema() -> Any:
    """The JSON Schema of a reader definition, with worked examples."""
    return call("GET", "/reader-schema")


@server.tool()
def list_review_statements() -> Any:
    """Statements waiting for a reader (format not recognised, or a reader that missed lines)."""
    return call("GET", "/assistant/review-statements")


@server.tool()
def get_statement_layout(import_id: str) -> Any:
    """The redacted layout (words with positions, or rows) of a statement waiting for a reader."""
    return call("GET", f"/assistant/review-statements/{import_id}/text")


@server.tool()
def list_readers() -> Any:
    """The household's readers."""
    return call("GET", "/assistant/readers")


@server.tool()
def get_reader(reader_id: str) -> Any:
    """One reader: current definition, versions and sample summaries."""
    return call("GET", f"/assistant/readers/{reader_id}")


@server.tool()
def validate_reader(
    definition: dict[str, Any], sample_import_ids: list[str], reader_id: str | None = None
) -> Any:
    """Dry-run a definition against samples (twice each) and the balance check. Saves nothing."""
    body: dict[str, Any] = {"definition": definition, "sample_import_ids": sample_import_ids}
    if reader_id:
        body["reader_id"] = reader_id
    return call("POST", "/assistant/readers/validate", body)


@server.tool()
def submit_reader(
    definition: dict[str, Any],
    sample_import_ids: list[str],
    reader_id: str | None = None,
    note: str = "",
) -> Any:
    """Save a new reader or a fix. Saved only if every sample passes the balance check exactly."""
    body: dict[str, Any] = {
        "definition": definition,
        "sample_import_ids": sample_import_ids,
        "note": note,
    }
    if reader_id:
        body["reader_id"] = reader_id
    return call("POST", "/assistant/readers/submit", body, key=str(uuid.uuid4()))


@server.tool()
def rerun_import(import_id: str) -> Any:
    """Read a statement in review again with the current reader. Posts nothing."""
    return call("POST", f"/assistant/imports/{import_id}/rerun")


def main() -> None:  # pragma: no cover  (starts the network server)
    server.run(transport="streamable-http")


if __name__ == "__main__":  # pragma: no cover
    main()

"""Anthropic Messages API with the owner's own key."""

from __future__ import annotations

import httpx

from pfm.ingestion.infrastructure.ai.port import AiError, Completion


class AnthropicReader:
    def __init__(self, api_key: str, http: httpx.Client | None = None) -> None:
        self._key = api_key
        self._http = http or httpx.Client(timeout=120)

    def complete(self, system: str, user: str, model: str) -> Completion:
        response = self._http.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": self._key, "anthropic-version": "2023-06-01"},
            json={
                "model": model,
                "max_tokens": 8000,
                "system": system,
                "messages": [{"role": "user", "content": user}],
            },
        )
        if response.status_code >= 400:
            raise AiError("The AI provider refused the request.")
        body = response.json()
        text = "".join(b.get("text", "") for b in body.get("content", []))
        usage = body.get("usage", {})
        return Completion(
            text, int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0))
        )

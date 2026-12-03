"""Any OpenAI-compatible chat endpoint (including local models) with the owner's key."""

from __future__ import annotations

import httpx

from pfm.ingestion.infrastructure.ai.port import AiError, Completion


class OpenAiCompatibleReader:
    def __init__(self, api_key: str, base_url: str, http: httpx.Client | None = None) -> None:
        self._key, self._base = api_key, base_url.rstrip("/")
        self._http = http or httpx.Client(timeout=120)

    def complete(self, system: str, user: str, model: str) -> Completion:
        response = self._http.post(
            f"{self._base}/chat/completions",
            headers={"Authorization": f"Bearer {self._key}"},
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            },
        )
        if response.status_code >= 400:
            raise AiError("The AI provider refused the request.")
        body = response.json()
        usage = body.get("usage", {})
        return Completion(
            body["choices"][0]["message"]["content"],
            int(usage.get("prompt_tokens", 0)),
            int(usage.get("completion_tokens", 0)),
        )

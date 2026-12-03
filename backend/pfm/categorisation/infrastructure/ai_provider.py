"""The Anthropic adapter for category suggestions (Q8 default). Only redacted text is sent."""

from __future__ import annotations

import httpx

DEFAULT_MODEL = "claude-haiku-5-5"
SYSTEM_PROMPT = (
    "You pick the single best spending category for a payee from the list given. "
    "Reply with exactly one category name from the list, or NONE."
)


class AnthropicSuggester:
    def __init__(
        self, api_key: str, http: httpx.Client | None = None, model: str = DEFAULT_MODEL
    ) -> None:
        self._key = api_key
        self._http = http or httpx.Client(timeout=30)
        self._model = model

    def suggest(self, payee_text: str, category_names: list[str]) -> str | None:
        response = self._http.post(
            "https://api.anthropic.com/v1/messages",
            headers={"x-api-key": self._key, "anthropic-version": "2023-06-01"},
            json={
                "model": self._model,
                "max_tokens": 30,
                "system": SYSTEM_PROMPT,
                "messages": [
                    {
                        "role": "user",
                        "content": f"Payee: {payee_text}\nCategories: " + "; ".join(category_names),
                    }
                ],
            },
        )
        if response.status_code >= 400:
            return None
        body = response.json()
        text = "".join(b.get("text", "") for b in body.get("content", [])).strip()
        return None if not text or text.upper() == "NONE" else text

"""Small helpers for the tax API tests."""

from __future__ import annotations

import itertools
from typing import Any

from rest_framework.test import APIClient

_counter = itertools.count(1)
BASE = "/api/v1/tax"


def key() -> dict[str, str]:
    return {"HTTP_IDEMPOTENCY_KEY": f"tax-test-key-{next(_counter):06d}"}


def post(client: APIClient, path: str, body: Any = None, **extra: Any) -> Any:
    return client.post(f"{BASE}{path}", body or {}, format="json", **key(), **extra)


def put(client: APIClient, path: str, body: Any) -> Any:
    return client.put(f"{BASE}{path}", body, format="json", **key())


def get(client: APIClient, path: str, **params: Any) -> Any:
    return client.get(f"{BASE}{path}", params)

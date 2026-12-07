"""Small helpers for the insurance API tests."""

from __future__ import annotations

import datetime as dt
import itertools
from typing import Any

from rest_framework.test import APIClient

_counter = itertools.count(1)
BASE = "/api/v1/insurance"


def key() -> dict[str, str]:
    return {"HTTP_IDEMPOTENCY_KEY": f"ins-test-key-{next(_counter):06d}"}


def post(client: APIClient, path: str, body: Any = None, **extra: Any) -> Any:
    return client.post(f"{BASE}{path}", body or {}, format="json", **key(), **extra)


def get(client: APIClient, path: str, **params: Any) -> Any:
    return client.get(f"{BASE}{path}", params)


def patch(client: APIClient, path: str, body: Any) -> Any:
    return client.patch(f"{BASE}{path}", body, format="json")


def policy_body(proposer: Any, **overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "policy_type": "health_floater",
        "insurer_name": "Sample Health Insurer",
        "plan_name": "Family plan",
        "number": "POL-1234-5678",
        "proposer_person_id": str(proposer),
        "original_start_date": "2025-01-15",
        "term_start_date": "2026-01-15",
        "term_end_date": "2027-01-14",
        "sum_assured": "1000000",
        "grace_period_days": 30,
        "insured": [{"person_id": str(proposer), "role": "insured_member"}],
        "nominees": [],
        "premium": {"amount": "24000", "frequency": "yearly", "first_due_date": "2026-12-15"},
    }
    body.update(overrides)
    return body


def day(offset: int = 0) -> dt.date:
    return dt.date(2026, 11, 30) + dt.timedelta(days=offset)

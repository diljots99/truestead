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


def spend(
    accounts: dict[str, Any], on: dt.date, amount: str, text: str, posted: bool = True
) -> Any:
    """A posted payment out of the household's bank account (an expense entry)."""
    from pfm.ledger.infrastructure.models import JournalEntry, JournalLine
    from tests.support.networth import post_entry

    if posted:
        return post_entry(
            on,
            [(accounts["expenses"], "D", amount), (accounts["hdfc"], "C", amount)],
            description=text,
        )
    entry = JournalEntry.objects.create(
        entry_date=on, description=text, kind="expense", source_type="owner_entry", created_by="t"
    )
    for number, (account, side) in enumerate(
        ((accounts["expenses"], "D"), (accounts["hdfc"], "C")), start=1
    ):
        JournalLine.objects.create(
            entry=entry,
            line_no=number,
            ledger_account=account,
            side=side,
            amount=amount,
            currency="INR",
        )
    return entry


def receive(accounts: dict[str, Any], on: dt.date, amount: str, text: str) -> Any:
    """A posted receipt into the household's bank account (an income entry)."""
    from tests.support.networth import post_entry

    return post_entry(
        on,
        [(accounts["hdfc"], "D", amount), (accounts["income"], "C", amount)],
        kind="income",
        description=text,
    )

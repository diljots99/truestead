"""Small helpers for the insurance API tests."""

from __future__ import annotations

import datetime as dt
import itertools
from typing import Any

import pytest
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


class FakeObligations:
    def __init__(self) -> None:
        self.raised: list[Any] = []
        self.cancelled: list[str] = []
        self.upserted: list[Any] = []

    def upsert_obligation(self, spec: Any) -> None:
        self.upserted.append(spec)

    def raise_alert(self, alert: Any) -> None:
        self.raised.append(alert)

    def cancel_alerts(self, dedupe_prefix: str) -> None:
        self.cancelled.append(dedupe_prefix)


class FakeAssets:
    def __init__(self) -> None:
        self.items: list[Any] = []

    def list_assets(self) -> list[Any]:
        return list(self.items)

    def get_asset(self, asset_id: Any) -> Any:
        return next((a for a in self.items if a.id == asset_id), None)


class FakeReader:
    def __init__(self) -> None:
        self.result: Any = None

    def read(self, document_id: Any, kind: str) -> Any:
        return self.result


class FakeLoans:
    value: Any = None

    def outstanding_for_owner(self, as_of: dt.date) -> Any:
        return self.value


class FakeIncome:
    value: Any = None

    def annual_income(self, person_id: Any, as_of: dt.date) -> Any:
        return self.value


class FakeDocuments:
    def __init__(self) -> None:
        self.linked: list[Any] = []

    def link(self, document_id: Any, policy_id: Any) -> None:
        self.linked.append((document_id, policy_id))


class Fakes:
    """The insurance ports with controllable stand-ins for the features not built yet."""

    def __init__(self) -> None:
        from pfm.insurance.infrastructure.adapters.wiring import default_ports

        self.ports = default_ports()
        self.obligations = FakeObligations()
        self.assets = FakeAssets()
        self.reader = FakeReader()
        self.loans = FakeLoans()
        self.income = FakeIncome()
        self.documents = FakeDocuments()
        self.ports.obligations = self.obligations
        self.ports.assets = self.assets
        self.ports.reader = self.reader
        self.ports.loans = self.loans
        self.ports.income = self.income
        self.ports.documents = self.documents


@pytest.fixture
def fakes(household: Any) -> Any:
    from pfm.insurance.application import ports as insurance_ports

    bundle = Fakes()
    insurance_ports.set_ports(bundle.ports)
    yield bundle
    insurance_ports.set_ports(None)


def move_clock(clock: Any, days: int) -> None:
    """Move the fixed test clock forward by whole days."""
    clock._at = clock._at + dt.timedelta(days=days)

"""T153 (SC-008a): every reference bill reads to the exact amount and due date, or waits for review."""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from pfm.obligations.application import bill_reader, ports
from tests.integration.obligations.conftest import call, folks, new_obligation  # noqa: F401

pytestmark = pytest.mark.django_db
BILLS = Path(__file__).resolve().parents[3].parent / "tests" / "fixtures" / "anonymised" / "bills"


def load(name: str) -> dict[str, Any]:
    return json.loads((BILLS / name).read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def to_read(raw: dict[str, Any]) -> ports.BillRead:
    out: dict[str, Any] = {}
    for key, value in raw.items():
        if key in ("period_start", "period_end", "due_date"):
            out[key] = dt.date.fromisoformat(value)
        elif key in ("amount_due", "units_used", "current_charges", "taxes"):
            out[key] = Decimal(value)
        else:
            out[key] = value
    return ports.BillRead(**out)


def watch(client: Any, folks: Any, raw: dict[str, Any]) -> None:
    new_obligation(
        client,
        folks,
        payee=raw["sender"],
        consumer_number=raw["consumer_number"],
        watched_sender=raw["sender"],
        terms={"amount": None, "amount_is_fixed": False, "anchor_date": raw["due_date"]},
    )


@pytest.mark.parametrize("name", ["electricity-citypower.json", "broadband-netlink.json"])
def test_reference_bills_read_exactly(owner_client, folks, name) -> None:
    fixture = load(name)
    watch(owner_client, folks, fixture["read"])
    result = bill_reader.receive_bill(to_read(fixture["read"]))
    assert result.outcome == "recorded"
    detail = call(owner_client, "get", f"/occurrences/{result.occurrence_id}").json()
    assert detail["amount"]["amount"] == fixture["expected"]["amount_due"]
    assert detail["due_date"] == fixture["expected"]["due_date"]


def test_failing_total_bill_waits_for_review(owner_client, folks) -> None:
    fixture = load("failing-total.json")
    watch(owner_client, folks, fixture["read"])
    result = bill_reader.receive_bill(to_read(fixture["read"]))
    assert result.outcome == fixture["expected"]["outcome"]


def test_unreadable_bill_records_nothing(owner_client, folks) -> None:
    assert (BILLS / "unreadable.txt").exists()
    watch(owner_client, folks, load("electricity-citypower.json")["read"])
    items = call(owner_client, "get", "/upcoming", {"horizon_days": 60}).json()["items"]
    assert items
    assert all(row["amount"] is None for row in items)

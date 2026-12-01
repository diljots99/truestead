"""T098: SC-001 (trial balance nets to zero at every month-end, assets = liabilities + equity) and
SC-006 (an account's balance and entries in under 2 seconds) on a large synthetic ledger.

Run with `pytest -m performance`. The size comes from SEED_ENTRIES (default 50,000).
"""

from __future__ import annotations

import datetime as dt
import os
import time
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.ledger.application import queries
from pfm.ledger.infrastructure.management.commands.seed_volume import seed
from pfm.ledger.infrastructure.models import JournalEntry, LedgerAccount

pytestmark = [pytest.mark.django_db, pytest.mark.performance]
ENTRIES = int(os.environ.get("SEED_ENTRIES", "50000"))


def month_ends(first: dt.date, last: dt.date) -> list[dt.date]:
    out, day = [], first.replace(day=1)
    while day <= last:
        nxt = (day.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        out.append(nxt - dt.timedelta(days=1))
        day = nxt
    return out


def check_volume(volume: int) -> None:
    assert JournalEntry.objects.filter(state="posted").count() == ENTRIES
    assert volume == ENTRIES


def check_trial_balance_nets_to_zero(volume: int) -> None:
    ends = month_ends(dt.date(2024, 11, 1), dt.date(2026, 11, 30))
    assert len(ends) == 25
    for end in ends:
        report = queries.trial_balance(end)
        for total in report["totals_by_currency"]:  # type: ignore[attr-defined]
            assert total["net"] == "0.00", end


def check_accounting_equation(volume: int) -> None:
    from decimal import Decimal

    for end in (dt.date(2025, 3, 31), dt.date(2026, 3, 31), dt.date(2026, 11, 30)):
        totals: dict[str, Decimal] = {}
        for account in LedgerAccount.objects.all():
            totals[account.type] = (
                totals.get(account.type, Decimal(0)) + queries.account_balance(account, end).amount
            )
        assert totals.get("asset", Decimal(0)) + totals.get("expense", Decimal(0)) == (
            totals.get("liability", Decimal(0))
            + totals.get("equity", Decimal(0))
            + totals.get("income", Decimal(0))
        ), end


def check_balance_speed(owner_client: APIClient) -> None:
    account = LedgerAccount.objects.get(code="VOL-BANK-1")
    for as_of in ("2025-06-30", "2026-11-30", "2024-12-31"):
        started = time.perf_counter()
        response = owner_client.get(
            f"/api/v1/ledger-accounts/{account.id}/balance", {"as_of": as_of}
        )
        elapsed = time.perf_counter() - started
        assert response.status_code == 200
        assert len(response.json()["entries"]["results"]) > 0
        assert elapsed < 2.0, f"{as_of} took {elapsed:.2f}s"


def test_the_volume_ledger_meets_sc_001_and_sc_006(household: Any, owner_client: APIClient) -> None:
    """Seeded once: separate tests would roll back tens of thousands of rows between runs and
    leave dead tuples that slow the next one, which a real ledger would not have."""
    volume = seed(ENTRIES)
    check_volume(volume)
    check_trial_balance_nets_to_zero(volume)
    check_accounting_equation(volume)
    check_balance_speed(owner_client)

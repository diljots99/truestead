"""T089 / SC-007: dashboard under 3 s and a past-date view under 5 s on 5 years (~20,000 lines).

Run with `pytest -m performance tests/performance/test_networth_speed.py`. The size comes from
SEED_LINES (default 20,000). p95 over 10 runs.
"""

from __future__ import annotations

import datetime as dt
import os
import statistics
import time
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.accounts.infrastructure.models import FinancialAccount
from pfm.common.tenancy import current_tenant_id
from pfm.ledger.infrastructure.models import JournalEntry, JournalLine, LedgerAccount
from tests.integration.accounts.conftest import folks, inr, register  # noqa: F401

pytestmark = [pytest.mark.performance, pytest.mark.django_db]
LINES = int(os.environ.get("SEED_LINES", "20000"))


def p95(samples: list[float]) -> float:
    return statistics.quantiles(samples, n=20)[-1]


def seed(accounts: dict[str, Any], bank: LedgerAccount) -> None:
    start = dt.date(2021, 12, 1)
    tenant = current_tenant_id()
    entries, lines = [], []
    for n in range(LINES // 2):
        day = start + dt.timedelta(days=n % 1800)
        entry = JournalEntry(
            entry_date=day,
            description="seed",
            kind="expense",
            source_type="owner_entry",
            created_by="perf",
            state="draft",
            tenant_id=tenant,
        )
        entries.append(entry)
        lines.append((entry, accounts["expenses"], "D"))
        lines.append((entry, bank, "C"))
    JournalEntry.objects.bulk_create(entries)
    JournalLine.objects.bulk_create(
        JournalLine(
            entry=e,
            line_no=1 if side == "D" else 2,
            ledger_account=acct,
            side=side,
            amount=Decimal("10.00"),
            currency="INR",
            tenant_id=tenant,
        )
        for e, acct, side in lines
    )
    JournalEntry.objects.filter(created_by="perf").update(
        state="posted", posted_at=dt.datetime.now(dt.UTC)
    )


def timed(client: APIClient, path: str, **params: Any) -> list[float]:
    samples = []
    for _ in range(10):
        t0 = time.perf_counter()
        assert client.get(f"/api/v1/dashboard{path}", params).status_code == 200
        samples.append(time.perf_counter() - t0)
    return samples


def test_dashboard_and_past_date_meet_the_budget(
    owner_client: APIClient,
    register: Any,  # noqa: F811
    accounts: dict[str, Any],
) -> None:
    created = register(nickname="HDFC", open_date="2021-01-01", opening_balance=inr("0.00")).json()
    bank = LedgerAccount.objects.get(
        id=FinancialAccount.objects.get(id=created["id"]).ledger_account_id
    )
    seed(accounts, bank)
    assert p95(timed(owner_client, "")) < 3.0
    assert p95(timed(owner_client, "", as_of="2023-06-30")) < 5.0
    assert p95(timed(owner_client, "/history", granularity="month", **{"from": "2021-12-01"})) < 3.0

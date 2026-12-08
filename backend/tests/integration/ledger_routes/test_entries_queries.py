"""The entry list reads a page in a fixed number of queries and matches the detail view."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.accounts.infrastructure.models import FinancialAccount
from pfm.ledger.infrastructure.models import EntryNote, EntryStatus, JournalEntry
from tests.integration.accounts.conftest import folks, inr, pair, register  # noqa: F401
from tests.support.volume_transfers import seed_transfer_volume

pytestmark = pytest.mark.django_db

MAX_QUERIES = 30  # per-request floor plus a fixed handful of page reads
PAGE = 60


@pytest.fixture
def ledger(pair: dict[str, Any]) -> None:
    out = FinancialAccount.objects.get(ledger_account_id=pair["out"])
    inn = FinancialAccount.objects.get(ledger_account_id=pair["in"])
    seed_transfer_volume(out, inn, matches=15, proposals=10, outside=15, spending=40)
    now = dt.datetime(2026, 11, 1, tzinfo=dt.UTC)
    entries = list(JournalEntry.objects.filter(created_by="volume").order_by("id")[:PAGE])
    for n, entry in enumerate(entries):
        EntryNote.objects.create(entry=entry, version=1, text=f"first {n}", created_by="t")
        EntryNote.objects.create(
            entry=entry, version=2, text="" if n % 5 == 0 else f"v2 {n}", created_by="t"
        )
        EntryStatus.objects.create(
            entry=entry, status="unverified", reason="seed", recorded_at=now, recorded_by="t"
        )
        if n % 3 == 0:
            EntryStatus.objects.create(
                entry=entry,
                status="verified",
                reason="checked",
                recorded_at=now + dt.timedelta(days=1),
                recorded_by="t",
            )


def test_a_page_of_entries_costs_a_fixed_number_of_queries(
    owner_client: APIClient, ledger: None, django_assert_max_num_queries: Any
) -> None:
    with django_assert_max_num_queries(MAX_QUERIES):
        response = owner_client.get(f"/api/v1/entries?page_size={PAGE}")
    assert response.status_code == 200
    assert len(response.json()["results"]) == PAGE


def test_each_listed_entry_equals_its_detail_view(owner_client: APIClient, ledger: None) -> None:
    rows = owner_client.get("/api/v1/entries?page_size=200").json()["results"]
    assert rows
    for row in rows[:25] + [r for r in rows if r["kind"] == "transfer"][:15]:
        detail = owner_client.get(f"/api/v1/entries/{row['id']}").json()
        assert row == detail


def test_the_list_shows_status_note_links_and_waiting_transfers(
    owner_client: APIClient, ledger: None
) -> None:
    rows = owner_client.get("/api/v1/entries?page_size=200").json()["results"]
    noted = [r for r in rows if r["note"]]
    assert len(noted) == 48 and all(
        r["note"].startswith("v2") for r in noted
    )  # latest version wins
    assert {"unverified", "verified"} <= {r["status"] for r in rows}
    waiting = [r for r in rows if r["awaiting_counterpart"]]
    linked = [r for r in rows if r["links"]]
    assert waiting and linked
    assert not {r["id"] for r in waiting} & {r["id"] for r in linked}
    assert all(r["plain_summary"] for r in rows)


def test_filtering_by_account_and_date_needs_no_duplicate_removal(
    owner_client: APIClient, ledger: None, pair: dict[str, Any]
) -> None:
    both = owner_client.get(
        "/api/v1/entries", {"account_id": pair["out"], "page_size": 200}
    ).json()["results"]
    ids = [r["id"] for r in both]
    assert len(ids) == len(set(ids)) and ids
    assert owner_client.get("/api/v1/entries", {"from": "2999-01-01"}).json()["results"] == []

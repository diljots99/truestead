"""T041: balances and reports never read entry status: Inferred counts in full (FR-013a)."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from pfm.audit.application.services import AuditActor
from pfm.common.money import Money
from pfm.ledger.application import posting, queries
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.domain.entries import EntryDraft, Line, Side

pytestmark = pytest.mark.django_db


def test_inferred_entries_count_in_full_and_status_is_never_queried(
    accounts: dict[str, Any],
) -> None:
    lines = (
        Line(accounts["expenses"].id, Side.DEBIT, Money("450"), "INR"),
        Line(accounts["hdfc"].id, Side.CREDIT, Money("450"), "INR"),
    )
    entry = posting.post(
        EntryDraft(dt.date(2026, 11, 3), "x", "expense", lines),
        PostingContext(actor=AuditActor("user", "1")),
    )
    assert entry.statuses.get().status == "Inferred"
    with CaptureQueriesContext(connection) as captured:
        balance = queries.account_balance(accounts["hdfc"], dt.date(2026, 11, 30))
        tb = queries.trial_balance(dt.date(2026, 11, 30))
        totals = queries.category_totals(dt.date(2026, 11, 1), dt.date(2026, 11, 30))
    assert balance == Money("-450")
    assert tb["totals_by_currency"][0]["net"] == "0.00"
    assert totals[0]["total"]["amount"] == "450.00"
    assert not any("entry_status" in q["sql"] for q in captured.captured_queries)

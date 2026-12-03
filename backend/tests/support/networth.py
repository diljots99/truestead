"""Helpers for F07 tests: post balanced entries straight into the ledger (no API round trip)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import JournalEntry, JournalLine


def post_entry(
    day: dt.date,
    lines: list[tuple[Any, str, str]],
    *,
    kind: str = "expense",
    posted_at: dt.datetime | None = None,
    description: str = "test",
) -> JournalEntry:
    """lines: (ledger account, "D"|"C", amount)."""
    entry = JournalEntry.objects.create(
        entry_date=day,
        description=description,
        kind=kind,
        source_type="owner_entry",
        created_by="t",
    )
    for number, (account, side, amount) in enumerate(lines, start=1):
        JournalLine.objects.create(
            entry=entry,
            line_no=number,
            ledger_account=account,
            side=side,
            amount=Decimal(amount),
            currency="INR",
        )
    repositories.mark_posted(entry, posted_by="t", posted_at=posted_at or dt.datetime.now(dt.UTC))
    return entry

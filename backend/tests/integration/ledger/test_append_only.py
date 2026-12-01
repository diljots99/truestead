"""T104: append-only tables reject UPDATE and DELETE, even as the application role."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.db import DatabaseError, connection, transaction

from pfm.audit.application.services import AuditActor
from pfm.common.money import Money
from pfm.identity.application.membership import actor_for
from pfm.ledger.application import evidence, periods, transactions
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.infrastructure.models import (
    Category,
    CategoryTag,
    EntryLink,
    EntryNote,
    EntryStatus,
    JournalEntry,
    PeriodEvent,
)

pytestmark = pytest.mark.django_db


@pytest.fixture
def rows(household: Any, accounts: dict[str, Any]) -> dict[str, str]:
    owner = actor_for(household["owner"].pk)
    audit = AuditActor("user", str(household["owner"].pk), "api", "")
    ctx = PostingContext(actor=audit)

    def spend(date: dt.date) -> JournalEntry:
        return transactions.record(
            transactions.TransactionRequest(
                kind="expense",
                date=date,
                description="x",
                amount=Money("10.00"),
                from_account_id=accounts["hdfc"].id,
                category_id=Category.objects.get(name="Groceries").id,
            ),
            owner,
            ctx,
        )

    first, second = spend(dt.date(2026, 11, 1)), spend(dt.date(2026, 11, 2))
    link = EntryLink.objects.create(
        from_entry=first, to_entry=second, link_type="replaces", created_by="x"
    )
    evidence.set_note(first, "n", audit)
    household["tenant"].period_locking_enabled = True
    household["tenant"].save()
    periods.lock("2026-10", owner, audit)
    return {
        "entry_link": str(link.id),
        "entry_status": str(EntryStatus.objects.first().id),  # type: ignore[union-attr]
        "category_tag": str(CategoryTag.objects.first().id),  # type: ignore[union-attr]
        "entry_note": str(EntryNote.objects.first().id),  # type: ignore[union-attr]
        "period_event": str(PeriodEvent.objects.first().id),  # type: ignore[union-attr]
    }


@pytest.mark.parametrize(
    "table", ["entry_link", "entry_status", "category_tag", "entry_note", "period_event"]
)
def test_update_and_delete_are_refused(table: str, rows: dict[str, str]) -> None:
    for sql in (f"UPDATE {table} SET id = id WHERE id = %s", f"DELETE FROM {table} WHERE id = %s"):
        with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
            cursor.execute(sql, [rows[table]])

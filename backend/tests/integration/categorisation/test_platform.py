"""RLS on every F05 table, the ingestion adapter and immutability (T021, T022, T144)."""

from __future__ import annotations

import datetime as dt
import uuid
from types import SimpleNamespace
from typing import Any

import pytest
from django.db import connection

from pfm.audit.application.services import SYSTEM
from pfm.audit.infrastructure.models import AuditRecord
from pfm.categorisation.application import engine, facts
from pfm.categorisation.infrastructure.models import Correction
from pfm.ledger.infrastructure.models import CategoryTag, JournalEntry, JournalLine

pytestmark = pytest.mark.django_db

TABLES = [
    "cat_rule",
    "cat_settings",
    "cat_starter_override",
    "cat_payee",
    "cat_payee_alias",
    "cat_payee_merge",
    "cat_entry_payee",
    "cat_attempt",
    "cat_queue",
    "cat_suggestion",
    "cat_correction",
    "cat_rule_proposal",
    "cat_apply_preview",
    "budget",
    "budget_rollover_rule",
    "budget_alert_state",
    "budget_alert",
    "budget_period_ack",
    "ins_recurring_proposal",
    "ins_spending_alert",
    "ins_spending_alert_entry",
    "ins_alert_suppression",
    "ins_settings",
]


@pytest.mark.parametrize("table", TABLES)
def test_every_f05_table_has_row_level_security(table: str) -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT relrowsecurity FROM pg_class WHERE relname = %s", [table])
        row = cursor.fetchone()
    assert row is not None and row[0] is True


def test_correction_rows_are_append_only(household: Any) -> None:
    from django.db import DatabaseError, transaction

    row = Correction.objects.create(
        line_id=uuid.uuid4(),
        entry_id=uuid.uuid4(),
        to_category_id=uuid.uuid4(),
        direction="first_tag",
    )
    with pytest.raises(DatabaseError), transaction.atomic():
        Correction.objects.filter(id=row.id).update(direction="recategorised")


def test_adapter_uses_the_parsed_upi_facts_from_ingestion(poster: Any, monkeypatch: Any) -> None:
    entry = poster("UPI/DR/123456789012/ZOMATO/HDFC/zomato@icici")
    parsed = SimpleNamespace(
        narration="UPI/DR/123456789012/ZOMATO/HDFC/zomato@icici",
        payee="ZOMATO",
        vpa="zomato@icici",
        upi_status="parsed",
    )
    monkeypatch.setattr(
        "pfm.ingestion.application.facts.line_facts", lambda ids: {entry.id: parsed}
    )
    got = facts.get_provider().facts([entry.id])[entry.id]
    assert got.payee == "ZOMATO" and got.vpa == "zomato@icici" and got.upi


def test_categorising_changes_no_entry_and_every_category_change_is_a_tag_version_with_audit(
    poster: Any, cat: Any
) -> None:
    entry = poster("UPI/DR/123456789012/ZOMATO/HDFC/zomato@icici")
    before_lines = list(JournalLine.objects.filter(entry=entry).values())
    before_entries = JournalEntry.objects.count()
    engine.categorise_entry(entry.id)
    line = entry.lines.get(ledger_account__type="expense")
    from pfm.ledger.application import categories

    categories.tag_line(line, cat("exp.travel"), source="owner", actor=SYSTEM)
    assert list(JournalLine.objects.filter(entry=entry).values()) == before_lines
    assert JournalEntry.objects.count() == before_entries  # no entry posted by a category change
    tags = CategoryTag.objects.filter(line=line).order_by("version")
    assert [t.version for t in tags] == [1, 2]
    assert AuditRecord.objects.filter(action="tag", object_id=str(line.id)).count() == 2
    assert dt.date(2026, 11, 3) == entry.entry_date

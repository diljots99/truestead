"""Quickstart scenario 1: upload, read, verify, post all-or-nothing, undo."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from pfm.ingestion.application import posting
from pfm.ingestion.infrastructure.models import ExtractedLine, ExtractedStatement, Import
from pfm.ledger.infrastructure.models import EntryStatus, JournalEntry
from tests.integration.ingestion.conftest import AUDIT
from tests.unit.ingestion.samples import gen

pytestmark = pytest.mark.django_db
KEY = "hdfc.bank_account.pdf"


def test_first_statement_waits_for_a_click_then_posts_verified(
    submit: Any, hdfc: Any, actor: Any
) -> None:
    result = submit(gen.statement(KEY))
    imp = result.imp
    assert imp.state == "ready", (
        imp.state,
        imp.error,
        list(imp.review_items.values_list("reason", "detail")),
    )
    assert str(imp.account_id) == hdfc["id"]
    assert imp.reader_key == KEY and imp.reader_kind == "builtin"
    st = ExtractedStatement.objects.get(import_obj=imp)
    assert st.gate_status == "pass" and st.gate_check == "chain"
    assert (
        JournalEntry.objects.filter(source_ref__import_id=str(imp.id)).count() == 0
    )  # nothing yet
    posted = posting.post_import(imp.id, actor, AUDIT)
    assert posted.state == "posted" and not posted.auto_posted and posted.statement_id
    entries = JournalEntry.objects.filter(source_ref__import_id=str(imp.id))
    assert entries.count() == 8
    for e in entries:
        assert e.source_type == "document" and e.source_ref["document_id"] == str(imp.document_id)
        assert EntryStatus.objects.filter(entry=e, status="Verified").exists()
    assert ExtractedLine.objects.filter(import_obj=imp, entry_id__isnull=False).count() == 8


def test_posting_twice_is_a_no_op(submit: Any, hdfc: Any, actor: Any) -> None:
    imp = submit(gen.statement(KEY)).imp
    posting.post_import(imp.id, actor, AUDIT)
    again = posting.post_import(imp.id, actor, AUDIT)
    assert again.state == "posted"
    assert JournalEntry.objects.filter(source_ref__import_id=str(imp.id)).count() == 8


def test_second_statement_posts_by_itself_and_same_file_is_not_a_second_import(
    submit: Any, hdfc: Any, actor: Any
) -> None:
    first = submit(gen.statement(KEY)).imp
    posting.post_import(first.id, actor, AUDIT)
    nov = gen.statement(
        KEY,
        start=dt.date(2026, 11, 1),
        end=dt.date(2026, 11, 30),
        opening=str(gen.statement(KEY).closing),
    )
    second = submit(nov, "nov.pdf").imp
    assert second.state == "posted" and second.auto_posted
    again = submit(nov, "nov-again.pdf")
    assert again.created is False and again.imp.id == second.id
    assert Import.objects.count() == 2


def test_undo_reverses_every_entry_and_a_reimport_is_possible(
    submit: Any, hdfc: Any, actor: Any
) -> None:
    from pfm.ledger.application import queries
    from pfm.ledger.infrastructure.models import LedgerAccount

    imp = submit(gen.statement(KEY)).imp
    posting.post_import(imp.id, actor, AUDIT)
    undone = posting.undo_import(imp.id, actor, AUDIT, "wrong account")
    assert undone.state == "undone"
    assert JournalEntry.objects.filter(kind="reversal").count() == 8
    again = posting.rerun(imp.id, AUDIT)
    assert again.state == "ready" and again.attempt == 2
    posting.post_import(imp.id, actor, AUDIT)
    del queries, LedgerAccount


def test_no_account_asks_for_one(submit: Any, actor: Any) -> None:
    imp = submit(gen.statement(KEY)).imp
    assert imp.state == "needs_review"
    reasons = list(imp.review_items.values_list("reason", flat=True))
    assert reasons == ["account_needed"]

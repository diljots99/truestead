"""Posting a statement costs a roughly constant number of queries per line, not dozens (and does
exactly what posting line by line did)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from pfm.audit.application.services import verify_chain
from pfm.documents.infrastructure.models import DocumentLink
from pfm.ingestion.application import posting
from pfm.ingestion.infrastructure.models import ExtractedLine
from pfm.ledger.application import accounts_port
from pfm.ledger.infrastructure.models import EntryReference, EntryStatus, JournalEntry
from tests.integration.ingestion.conftest import AUDIT
from tests.unit.ingestion.samples import gen

pytestmark = pytest.mark.django_db
KEY = "hdfc.bank_account.pdf"
LINES = 40


def big_statement(count: int) -> Any:
    txns = [
        gen.Txn(
            dt.date(2026, 10, 1 + i % 28),
            f"UPI/DR/{100000000000 + i}/Shop {i}/HDFC/s{i}@okhdfc",
            Decimal("10.00") + i,
            Decimal(0),
        )
        for i in range(count)
    ]
    return gen.Statement(
        KEY, txns, Decimal("100000.00"), dt.date(2026, 10, 1), dt.date(2026, 10, 31)
    )


def test_posting_forty_lines_is_a_bounded_number_of_queries(
    submit: Any, hdfc: Any, actor: Any, django_assert_max_num_queries: Any
) -> None:
    imp = submit(big_statement(LINES)).imp
    assert imp.state == "ready", imp.error
    # About 20 per line today (the entry itself); it was about 80, so a regression is obvious.
    with django_assert_max_num_queries(LINES * 24 + 60):
        posted = posting.post_import(imp.id, actor, AUDIT)
    assert posted.state == "posted"
    entries = JournalEntry.objects.filter(source_ref__import_id=str(imp.id))
    assert entries.count() == LINES
    assert EntryStatus.objects.filter(entry__in=entries, status="Verified").count() == LINES
    assert ExtractedLine.objects.filter(import_obj=imp, entry_id__isnull=False).count() == LINES
    links = DocumentLink.objects.filter(target_type="journal_entry", document_id=imp.document_id)
    assert links.count() == LINES and all(link.is_evidence for link in links)
    refs = accounts_port.references_for([e.id for e in entries])
    assert len(refs) == LINES
    assert EntryReference.objects.filter(source="import").count() == LINES
    assert verify_chain()[0]  # the audit chain written in one go is still unbroken
    assert posting.post_import(imp.id, actor, AUDIT).state == "posted"  # a retry does nothing

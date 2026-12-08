"""Bulk helpers the ledger and vault give a statement posting."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from pfm.audit.application.services import AuditActor
from pfm.common.problems import NotVisible, Problem
from pfm.documents.application import links
from pfm.documents.infrastructure.models import Document
from pfm.ledger.application import accounts_port
from pfm.ledger.infrastructure.models import EntryReference

pytestmark = pytest.mark.django_db
AUDIT = AuditActor("user", "u1", "api", "")


def test_add_references_normalises_dedupes_and_skips_what_exists(
    household: Any, accounts: dict[str, Any]
) -> None:
    from pfm.ledger.infrastructure.models import JournalEntry
    from tests.integration.ledger.test_entries_posted_event import record

    entry = record(household, accounts)
    assert isinstance(entry, JournalEntry)
    rows = [
        (entry.id, "upi_rrn", "ab-12 34"),
        (entry.id, "upi_rrn", "AB1234"),
        (entry.id, "other", "Z9"),
    ]
    assert accounts_port.add_references(rows, "import", "u1") == 2
    assert accounts_port.add_references(rows, "import", "u1") == 0  # already there
    assert accounts_port.add_references([], "import", "u1") == 0
    assert set(EntryReference.objects.values_list("value", flat=True)) == {"AB1234", "Z9"}
    with pytest.raises(Problem):
        accounts_port.add_references(rows, "bogus", "u1")
    with pytest.raises(Problem):
        accounts_port.add_references([(entry.id, "nope", "1")], "import", "u1")
    with pytest.raises(Problem):
        accounts_port.add_references([(entry.id, "other", "--")], "import", "u1")


def test_link_new_makes_every_link_and_refuses_a_missing_or_binned_document(
    household: Any, accounts: dict[str, Any]
) -> None:
    from tests.integration.ledger.test_entries_posted_event import record

    entry = record(household, accounts)
    doc = Document.objects.create(
        sha256="a" * 64,
        media_type="application/pdf",
        size_bytes=1,
        storage_key="k/a",
        wrapped_data_key=b"w",
        created_by="1",
    )
    assert (
        links.link_new(
            AUDIT, doc.id, "journal_entry", [(entry.id, {"page": 2}), (uuid.uuid4(), None)]
        )
        == 2
    )
    with pytest.raises(links.BadLocator):
        links.link_new(AUDIT, doc.id, "journal_entry", [(entry.id, {"bogus": 1})])
    with pytest.raises(NotVisible):
        links.link_new(AUDIT, uuid.uuid4(), "journal_entry", [(entry.id, None)])
    Document.objects.filter(id=doc.id).update(
        lifecycle="in_bin", binned_at=doc.created_at, binned_by="1"
    )
    with pytest.raises(links.NotLinkable):
        links.link_new(AUDIT, doc.id, "journal_entry", [(entry.id, None)])

"""T011: detail, filename and link constraints."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import pytest
from django.db import IntegrityError, transaction

from pfm.documents.infrastructure.models import (
    Document,
    DocumentDetail,
    DocumentFilename,
    DocumentLink,
)

pytestmark = pytest.mark.django_db


def doc(n: int) -> Document:
    sha = f"{n:064x}"
    return Document.objects.create(
        sha256=sha,
        media_type="application/pdf",
        size_bytes=1,
        storage_key=sha,
        wrapped_data_key=b"w",
        created_by="1",
    )


def detail(d: Document, **kw: Any) -> DocumentDetail:
    return DocumentDetail.objects.create(document=d, **kw)


def test_supersedes_is_unique_and_not_self(household: Any) -> None:
    old, a, b = doc(1), doc(2), doc(3)
    detail(a, supersedes=old)
    with pytest.raises(IntegrityError), transaction.atomic():
        detail(b, supersedes=old)
    with pytest.raises(IntegrityError), transaction.atomic():
        detail(old, supersedes=old)


def test_renew_by_must_not_be_after_expiry(household: Any) -> None:
    d = doc(4)
    with pytest.raises(IntegrityError), transaction.atomic():
        detail(d, expires_on=dt.date(2026, 1, 1), renew_by=dt.date(2026, 2, 1))
    other = doc(5)
    detail(other, expires_on=dt.date(2026, 2, 1), renew_by=dt.date(2026, 1, 1))


def test_tags_and_notes_round_trip(household: Any) -> None:
    d = detail(doc(6), tags=["a", "b"], notes="n" * 2000)
    d.refresh_from_db()
    assert d.tags == ["a", "b"]
    assert len(d.notes) == 2000


def test_filename_unique_per_document(household: Any) -> None:
    d = doc(7)
    DocumentFilename.objects.create(document=d, filename="a.pdf")
    with pytest.raises(IntegrityError), transaction.atomic():
        DocumentFilename.objects.create(document=d, filename="a.pdf")


def test_link_unique_per_document_target_and_locator(household: Any) -> None:
    d, target = doc(8), uuid.uuid4()

    def link(locator: Any) -> DocumentLink:
        return DocumentLink.objects.create(
            document=d,
            target_type="journal_entry",
            target_id=target,
            locator=locator,
            created_by="1",
        )

    link({"page": 1})
    link({"page": 2})  # the same record at another place is allowed
    link(None)
    for locator in ({"page": 1}, None):
        with pytest.raises(IntegrityError), transaction.atomic():
            link(locator)

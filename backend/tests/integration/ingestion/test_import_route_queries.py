"""The import list routes cost a constant number of queries, however many imports there are."""

from __future__ import annotations

import datetime as dt
import itertools
from decimal import Decimal
from typing import Any

import pytest

from pfm.common.clock import get_clock
from pfm.common.tenancy import current_tenant_id
from pfm.documents.infrastructure.models import Document
from pfm.ingestion.infrastructure.models import (
    ExtractedLine,
    ExtractedStatement,
    Import,
    ReviewItem,
)

pytestmark = pytest.mark.django_db

ROWS = 12
_serial = itertools.count(1)


def _make_imports(account_id: Any, state: str, count: int = ROWS) -> list[Import]:
    made = []
    for _ in range(count):
        document = Document.objects.create(
            sha256=f"{next(_serial):064x}",
            media_type="application/pdf",
            size_bytes=1,
            storage_key=f"k/{next(_serial)}",
            wrapped_data_key=b"w",
            created_by="1",
        )
        imp = Import.objects.create(
            document_id=document.id,
            state=state,
            account_id=account_id,
            posted_at=get_clock().now() if state == "posted" else None,
            reader_key="sample.reader",
            reader_version=1,
        )
        ExtractedStatement.objects.create(
            import_obj=imp,
            institution_code="HDFC",
            period_start=dt.date(2026, 10, 1),
            period_end=dt.date(2026, 10, 31),
            extraction_version=2,
        )
        ExtractedLine.objects.bulk_create(
            [
                ExtractedLine(
                    tenant_id=current_tenant_id(),
                    import_obj=imp,
                    extraction_version=version,
                    ordinal=n,
                    narration="x",
                    description="x",
                    amount=Decimal("1.00"),
                    direction="debit",
                )
                for version in (1, 2)
                for n in range(1, 4)
            ]
        )
        if state == "needs_review":
            ReviewItem.objects.create(import_obj=imp, reason="gate_failed")
            ReviewItem.objects.create(import_obj=imp, reason="duplicates_to_decide")
        made.append(imp)
    return made


def test_import_list_costs_the_same_for_one_import_or_many(
    owner_client: Any, hdfc: Any, django_assert_max_num_queries: Any
) -> None:
    _make_imports(hdfc["id"], "needs_review")
    with django_assert_max_num_queries(16):
        body = owner_client.get("/api/v1/imports?limit=50").json()
    assert len(body["results"]) == ROWS
    first = body["results"][0]
    assert first["line_count"] == 3  # only the lines of the statement's own extraction
    assert first["review_reasons"] == ["gate_failed", "duplicates_to_decide"]
    assert first["period_end"] == "2026-10-31"


def test_import_list_filters_by_month(owner_client: Any, hdfc: Any) -> None:
    _make_imports(hdfc["id"], "ready", 2)
    found = owner_client.get("/api/v1/imports?month=2026-10").json()["results"]
    assert len(found) == 2
    assert owner_client.get("/api/v1/imports?month=2026-09").json()["results"] == []
    assert owner_client.get("/api/v1/imports?month=2026-13").json()["results"] == []
    december = _make_imports(hdfc["id"], "ready", 1)[0]
    ExtractedStatement.objects.filter(import_obj=december).update(period_end=dt.date(2026, 12, 31))
    assert [
        r["id"] for r in owner_client.get("/api/v1/imports?month=2026-12").json()["results"]
    ] == [str(december.id)]


def test_posted_today_costs_a_constant_number_of_queries(
    owner_client: Any, hdfc: Any, django_assert_max_num_queries: Any
) -> None:
    posted = _make_imports(hdfc["id"], "posted")
    old = _make_imports(hdfc["id"], "posted", 1)[0]
    Import.objects.filter(id=old.id).update(posted_at=get_clock().now() - dt.timedelta(days=3))
    with django_assert_max_num_queries(16):
        body = owner_client.get("/api/v1/imports/posted-today").json()
    assert {r["id"] for r in body} == {str(i.id) for i in posted}


def test_month_overview_costs_a_constant_number_of_queries(
    owner_client: Any, hdfc: Any, make_account: Any, django_assert_max_num_queries: Any
) -> None:
    others = [make_account(nickname=f"Account {n}", last4=f"10{n:02d}") for n in range(5)]
    _make_imports(hdfc["id"], "needs_review", 3)
    for other in others:
        _make_imports(other["id"], "needs_review", 2)
    with django_assert_max_num_queries(16):
        body = owner_client.get("/api/v1/imports/overview?month=2026-10").json()
    rows = {r["account_id"]: r for r in body["accounts"]}
    assert rows[hdfc["id"]]["status"] == "in_review"
    assert rows[hdfc["id"]]["review_reasons"] == ["gate_failed", "duplicates_to_decide"]
    assert body["totals"]["in_review"] == 6

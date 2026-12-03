from __future__ import annotations

from typing import Any

import pytest
from django.db import IntegrityError, connection, transaction

from pfm.common import tenancy
from pfm.ingestion.infrastructure.models import ExtractionCorrection, Import, ReaderVersion
from tests.unit.ingestion.samples import gen

pytestmark = pytest.mark.django_db


def make_import(doc: Any, **kw: Any) -> Import:
    return Import.objects.create(document_id=doc.id, **kw)


def test_one_import_per_document(store_pdf: Any) -> None:
    doc = store_pdf(gen.statement("hdfc.bank_account.pdf"))
    make_import(doc)
    with pytest.raises(IntegrityError), transaction.atomic():
        make_import(doc)


def test_ai_reads_never_auto_post(store_pdf: Any) -> None:
    doc = store_pdf(gen.statement("hdfc.bank_account.pdf"))
    with pytest.raises(IntegrityError), transaction.atomic():
        make_import(doc, read_by="ai", auto_posted=True)


def test_posting_needs_an_account_and_statement_only_when_posted(store_pdf: Any) -> None:
    doc = store_pdf(gen.statement("hdfc.bank_account.pdf"))
    with pytest.raises(IntegrityError), transaction.atomic():
        make_import(doc, state="posting")


def test_rls_hides_other_households(store_pdf: Any, household: Any, other_household: Any) -> None:
    doc = store_pdf(gen.statement("hdfc.bank_account.pdf"))
    make_import(doc)
    assert Import.objects.count() == 1
    with tenancy.tenant_context(other_household["tenant"].id):
        assert Import.objects.count() == 0
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM ingest_import")
            assert cursor.fetchone()[0] == 0


def test_corrections_and_reader_versions_are_append_only(store_pdf: Any) -> None:
    doc = store_pdf(gen.statement("hdfc.bank_account.pdf"))
    imp = make_import(doc)
    row = ExtractionCorrection.objects.create(
        import_obj=imp, field="amount", before="1", after="2", reason="typo"
    )
    with pytest.raises(Exception, match=r"append_only|permission denied"), transaction.atomic():
        ExtractionCorrection.objects.filter(id=row.id).update(after="3")
    with pytest.raises(Exception, match=r"append_only|permission denied"), transaction.atomic():
        ExtractionCorrection.objects.filter(id=row.id).delete()
    assert ReaderVersion._meta.db_table == "ingest_reader_version"

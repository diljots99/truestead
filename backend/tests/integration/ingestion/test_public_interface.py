"""The interface other features were specified against (plan: binding table)."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.ingestion.application import card_summary, facts, kinds, posting, readings, routes
from pfm.ingestion.domain.engine import Extraction
from tests.integration.ingestion.conftest import AUDIT
from tests.unit.ingestion.samples import gen

pytestmark = pytest.mark.django_db
KEY = "hdfc.bank_account.pdf"


def test_register_statement_kind_and_registry() -> None:
    kinds.clear()
    calls: list[Any] = []
    kind = kinds.register_statement_kind(
        "loan_soa", [], lambda ex: kinds.GateResult(True), lambda ex, i: calls.append(i)
    )
    assert kinds.get("loan_soa") is kind and kinds.registered() == ["loan_soa"]
    assert kind.gate(Extraction("x")).passed
    kind.apply(Extraction("x"), uuid.uuid4())
    assert len(calls) == 1
    kinds.clear()
    assert kinds.get("loan_soa") is None


def test_card_summary_and_routes_are_null_until_registered() -> None:
    card_summary.clear()
    summary = card_summary.CardSummary(
        Decimal(1), Decimal(2), None, None, None, Decimal(1), Decimal(0)
    )
    assert card_summary.check(uuid.uuid4(), summary) is None
    seen = []
    card_summary.register(
        lambda account, s: card_summary.SummaryCheck(True),
        lambda account, s, doc, entries: seen.append(entries) or "ok",
    )
    assert card_summary.check(uuid.uuid4(), summary).balanced  # type: ignore[union-attr]
    assert card_summary.record(uuid.uuid4(), summary, uuid.uuid4(), []) == "ok"
    card_summary.clear()
    routes.clear()
    routes.register_mail_route(" Bureau@Example.test ", lambda doc, sender: True)
    assert routes.route_for("bureau@example.test")[0].handler(uuid.uuid4(), "x")
    assert routes.route_for("other@example.test") == []
    routes.clear()


def test_line_facts_for_posted_entries(submit: Any, hdfc: Any, actor: Any) -> None:
    from pfm.ingestion.infrastructure.models import ExtractedLine

    imp = submit(gen.statement(KEY)).imp
    posting.post_import(imp.id, actor, AUDIT)
    line = ExtractedLine.objects.get(import_obj=imp, ordinal=1)
    got = facts.line_facts([line.entry_id])  # type: ignore[list-item]
    f = got[line.entry_id]  # type: ignore[index]
    assert (f.payee, f.vpa, f.rrn, f.bank) == ("Ravi Kumar", "ravi@okhdfc", "123456789012", "HDFC")
    plain = ExtractedLine.objects.get(import_obj=imp, ordinal=5)
    assert facts.line_facts([plain.entry_id])[plain.entry_id].payee is None  # type: ignore[index,list-item]
    assert facts.line_facts([uuid.uuid4()]) == {}


def test_read_document_suggestions_and_no_reader(household: Any, store_pdf: Any) -> None:
    definition = {
        "schema_version": 1,
        "key": "invoice.sample",
        "name": "Sample invoice",
        "institution_code": None,
        "statement_type": "document",
        "document_kind": "invoice",
        "input": "pdf",
        "detect": {"min_score": 10, "markers": [{"pattern": "STATE BANK", "weight": 10}]},
        "fields": {"holder_name": {"pattern": "Customer: (?P<value>.+)$", "type": "text"}},
        "conventions": {
            "date_formats": ["DD MMM YYYY"],
            "amount": {"thousands": ",", "decimal": ".", "negative": "minus"},
        },
    }
    readings.register_builtin(definition)
    doc = store_pdf(gen.statement("sbi.bank_account.pdf"))
    got = readings.read_document(doc.id, "invoice")
    assert got.reader_key == "invoice.sample"
    assert [(s.field, s.value, s.confidence) for s in got.suggestions] == [
        ("holder_name", "TEST HOLDER ONE", 1.0)
    ]
    with pytest.raises(readings.NoReader):
        readings.read_document(doc.id, "warranty")

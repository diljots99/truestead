"""Layouts from every kind of file, account support, module kinds, replacement documents."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from pfm.accounts.application import ingestion_support as support
from pfm.common import events
from pfm.common.ingestion_events import (
    AlertDiscrepancyRaised,
    ImportFailed,
    ImportNeedsReview,
    ImportPosted,
    MailboxNeedsReconnect,
)
from pfm.common.problems import Problem
from pfm.documents.application import layout as vault_layout
from pfm.documents.application import services as documents
from pfm.documents.infrastructure.recognizer import Recognised, set_recognizer
from pfm.ingestion.application import intake, kinds, posting, readers
from pfm.ingestion.application.layouts import of_bytes
from pfm.ingestion.domain.engine import Extraction
from pfm.ingestion.infrastructure.models import Import
from tests.integration.ingestion.conftest import AUDIT
from tests.unit.ingestion.samples import gen

pytestmark = pytest.mark.django_db
KEY = "hdfc.bank_account.pdf"


def test_layouts_of_each_kind_of_file() -> None:
    sheet = of_bytes("text/csv", b"Date,Description,Amount\n01/10/2026,Tea,10.00\n")
    assert sheet.kind == "sheet" and sheet.lines[0].cells[0] == "Date"
    xlsx = of_bytes(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        gen.render_xlsx([["a", "b"], ["1", "2"]]),
    )
    assert xlsx.kind == "sheet" and xlsx.lines[1].cells == ("1", "2")
    eml = of_bytes("message/rfc822", gen.alert_eml("Hello there"))
    assert eml.kind == "email" and any("Hello there" in ln.text for ln in eml.lines)
    text = of_bytes("text/plain", b"line one\nline two")
    assert [ln.text for ln in text.lines] == ["line one", "line two"]
    with pytest.raises(Exception, match="cannot be read"):
        of_bytes("image/png", b"x")


def test_scanned_page_is_flagged_and_uses_the_recognizer(
    household: Any, f09: dict[str, bytes]
) -> None:
    class Fake:
        engine = "fake"

        def recognise(self, png: bytes, languages: tuple[str, ...] = ()) -> Recognised:
            return Recognised("Opening Balance 1.00\nClosing Balance 2.00", 88.0, "fake")

    set_recognizer(Fake())
    try:
        doc = documents.store(f09["scan_en.pdf"], "scan.pdf", AUDIT, source="ingestion").document
        out = vault_layout.layout(doc)
    finally:
        set_recognizer(None)
    assert out.scanned and next(w.text for w in out.words).startswith("Opening")
    assert out.words[0].confidence == 88.0


def test_a_scan_nobody_can_read_comes_back_empty_and_flagged(
    household: Any, f09: dict[str, bytes]
) -> None:
    from pfm.documents.infrastructure.recognizer import RecognitionFailed

    class Broken:
        engine = "broken"

        def recognise(self, png: bytes, languages: tuple[str, ...] = ()) -> Recognised:
            raise RecognitionFailed("no")

    set_recognizer(Broken())
    try:
        doc = documents.store(f09["scan_en.pdf"], "scan2.pdf", AUDIT, source="ingestion").document
        out = vault_layout.layout(doc)
    finally:
        set_recognizer(None)
    assert out.scanned and out.words == []


def test_locked_statement_asks_for_a_password_then_reads(
    owner_client: Any, hdfc: Any, actor: Any, f09: dict[str, bytes], settings: Any
) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    imp = intake.submit(actor, AUDIT, f09["locked.pdf"], "bank-statement.pdf").imp
    assert imp.state == "needs_review"
    assert list(imp.review_items.values_list("reason", flat=True)) == ["password_needed"]
    wrong = owner_client.post(
        f"/api/v1/imports/{imp.id}/unlock", {"password": "nope"}, format="json"
    )
    assert wrong.status_code in (401, 403, 409, 422)
    right = owner_client.post(
        f"/api/v1/imports/{imp.id}/unlock", {"password": "test-password-only"}, format="json"
    )
    assert right.status_code == 200
    reasons = {r["reason"] for r in right.json()["review"]}
    assert "password_needed" not in reasons and "format_unrecognised" in reasons


def test_account_support_lookups(actor: Any, hdfc: Any) -> None:
    found = support.find_accounts(
        number_index=None, institution_code="HDFC", last4="1234", is_card=False
    )
    assert [a.id for a in found] == [uuid.UUID(hdfc["id"])]
    assert (
        support.find_accounts(
            number_index=None, institution_code="HDFC", last4="0000", is_card=False
        )
        == []
    )
    assert (
        support.find_accounts(number_index=None, institution_code=None, last4="1234", is_card=False)
        == []
    )
    assert (
        support.find_accounts(
            number_index="x" * 64, institution_code="HDFC", last4="1234", is_card=True
        )
        == []
    )
    assert support.blind_index_of("not a number!!") is None
    index = support.blind_index_of("50100123451234")
    assert (
        index
        and support.find_accounts(
            number_index=index, institution_code=None, last4=None, is_card=False
        )
        == []
    )
    assert (
        support.prefill_for_new_account(institution_code="SBI", last4="1", is_card=True)["type"]
        == "credit_card"
    )
    assert support.previous_closing(uuid.UUID(hdfc["id"]), dt.date(2026, 10, 1)) is None
    assert [a.id for a in support.open_accounts()] == [uuid.UUID(hdfc["id"])]
    assert support.get(uuid.UUID(hdfc["id"])).statements_expected is True


def test_create_a_bank_account_from_a_statement_but_not_a_card(actor: Any) -> None:
    created = support.create_from_statement(
        actor,
        AUDIT,
        name="New Savings",
        type_="savings",
        institution_code="SBI",
        last4="4321",
        open_date=dt.date(2026, 10, 1),
        opening_balance=Decimal("1000.00"),
    )
    assert created.last4 == "4321" and created.institution_code == "SBI"
    with pytest.raises(Problem, match="credit limit"):
        support.create_from_statement(
            actor,
            AUDIT,
            name="Card",
            type_="credit_card",
            institution_code="SBICARD",
            last4="1",
            open_date=dt.date(2026, 10, 1),
            opening_balance=None,
        )


def test_a_module_kind_reads_gates_and_applies(household: Any, actor: Any, settings: Any) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    kinds.clear()
    applied: list[uuid.UUID] = []
    definition = {
        "schema_version": 1,
        "key": "soa.sample",
        "name": "Sample SOA",
        "institution_code": None,
        "statement_type": "document",
        "document_kind": "loan_soa",
        "input": "pdf",
        "detect": {"min_score": 10, "markers": [{"pattern": "HDFC BANK LIMITED", "weight": 10}]},
        "fields": {
            "closing_balance": {
                "pattern": "Closing Balance: (?P<value>[\\d,\\.]+)",
                "type": "amount",
                "region": "last_page",
            }
        },
        "conventions": {
            "date_formats": ["DD/MM/YY"],
            "amount": {"thousands": ",", "decimal": ".", "negative": "minus"},
        },
    }
    st = gen.statement(KEY)

    def gate(ex: Extraction) -> kinds.GateResult:
        ok = ex.fields.get("closing_balance") == st.closing
        return kinds.GateResult(ok, "" if ok else "closing balance differs")

    kinds.register_statement_kind("loan_soa", [definition], gate, lambda ex, i: applied.append(i))
    try:
        imp = intake.submit(actor, AUDIT, gen.render_pdf(st), "soa.pdf", kind="loan_soa").imp
        assert imp.state == "ready" and imp.reader_key == "soa.sample"
        done = posting.post_import(imp.id, actor, AUDIT)
        assert done.state == "posted" and applied == [imp.id]
        bad = gen.statement(KEY, opening="10001.00")
        failed = intake.submit(actor, AUDIT, gen.render_pdf(bad), "soa2.pdf", kind="loan_soa").imp
        assert failed.state == "needs_review"
        assert failed.review_items.get().detail["reason"] == "closing balance differs"
        orphan = intake.submit(
            actor,
            AUDIT,
            gen.render_pdf(gen.statement("sbi.bank_account.pdf")),
            "x.pdf",
            kind="nobody",
        ).imp
        assert orphan.state == "needs_review"  # no reader for that kind
        ghost = {**definition, "key": "ghost.sample", "document_kind": "ghost"}
        readers.register_builtin(ghost)
        lost = intake.submit(
            actor, AUDIT, gen.render_pdf(st) + b"\n% ghost", "ghost.pdf", kind="ghost"
        ).imp
        assert lost.state == "failed" and "No module is registered" in (lost.error or "")
        kinds.clear()
        with pytest.raises(posting.NotReady, match="No module"):
            posting._post_kind(Import(kind="loan_soa"), AUDIT)
    finally:
        kinds.clear()
        readers._extra_builtins.clear()


def test_replacement_document_closes_the_import_it_replaces(
    owner_client: Any, hdfc: Any, settings: Any
) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    broken = gen.statement(KEY)
    broken.rows[1]["balance"] += 5
    first = owner_client.post(
        "/api/v1/imports",
        {
            "file": SimpleUploadedFile(
                "a.pdf", gen.render_pdf(broken), content_type="application/pdf"
            )
        },
        format="multipart",
    ).json()["import"]
    assert first["state"] == "needs_review"
    replacement = owner_client.post(
        f"/api/v1/imports/{first['id']}/replace-document",
        {
            "file": SimpleUploadedFile(
                "b.pdf", gen.render_pdf(gen.statement(KEY)), content_type="application/pdf"
            )
        },
        format="multipart",
    )
    assert replacement.status_code == 202 and replacement.json()["import"]["state"] == "ready"
    new_id = replacement.json()["import"]["id"]
    post = owner_client.post(
        f"/api/v1/imports/{new_id}/post", {}, format="json", HTTP_IDEMPOTENCY_KEY="replace-1"
    )
    assert post.status_code == 200
    assert owner_client.get(f"/api/v1/imports/{first['id']}").json()["state"] == "duplicate"
    nothing = owner_client.post(
        f"/api/v1/imports/{first['id']}/replace-document", {}, format="multipart"
    )
    assert nothing.status_code == 422
    posted = owner_client.post(
        f"/api/v1/imports/{new_id}/replace-document",
        {"file": SimpleUploadedFile("c.pdf", b"x")},
        format="multipart",
    )
    assert posted.status_code == 422


def test_events_are_plain_data() -> None:
    tenant, other = uuid.uuid4(), uuid.uuid4()
    seen: list[Any] = []
    for kind in (
        ImportPosted,
        ImportNeedsReview,
        ImportFailed,
        MailboxNeedsReconnect,
        AlertDiscrepancyRaised,
    ):
        events.register(kind, seen.append)
    events.publish(ImportPosted(tenant, other, None, 3, True))
    events.publish(ImportNeedsReview(tenant, other, ("gate_failed",)))
    events.publish(ImportFailed(tenant, other, "x"))
    events.publish(MailboxNeedsReconnect(tenant, other, "a@b.test"))
    events.publish(AlertDiscrepancyRaised(tenant, other, other))
    assert len(seen) == 5
    for kind in (
        ImportPosted,
        ImportNeedsReview,
        ImportFailed,
        MailboxNeedsReconnect,
        AlertDiscrepancyRaised,
    ):
        events.clear(kind)

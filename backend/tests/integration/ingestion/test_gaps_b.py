"""Remaining branches, part B: pipeline and posting paths, cards, readers, small helpers."""

from __future__ import annotations

import copy
import dataclasses
import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.ingestion.application import (
    card_summary,
    kinds,
    layouts,
    pipeline,
    posting,
    readers,
    readings,
    review,
    reviews,
    runner,
)
from pfm.ingestion.domain import engine
from pfm.ingestion.infrastructure.models import (
    AccountImportSetting,
    ExtractedLine,
    ExtractedStatement,
    Import,
    LineMatch,
    Reader,
)
from tests.integration.accounts.conftest import inr, payload
from tests.integration.accounts.conftest import post as api_post
from tests.integration.ingestion.conftest import AUDIT
from tests.unit.ingestion.samples import gen

pytestmark = pytest.mark.django_db
KEY = "hdfc.bank_account.pdf"


def reasons(imp: Import) -> list[str]:
    return sorted(imp.review_items.filter(state="open").values_list("reason", flat=True))


# ---- reading paths


def test_unreadable_file_fails_then_rereads(
    submit: Any, actor: Any, f09: dict[str, bytes], hdfc: Any
) -> None:
    from pfm.ingestion.application import intake

    imp = intake.submit(actor, AUDIT, f09["receipt_en.png"], "photo.png").imp
    assert imp.state == "failed" and "could not be read" in (imp.error or "")
    again = posting.rerun(imp.id, AUDIT)
    assert again.state == "failed" and again.attempt == 2


def test_saved_password_path_reads_after_unlocking(
    submit: Any, actor: Any, f09: dict[str, bytes], monkeypatch: Any
) -> None:
    from pfm.documents.application import layout as vault_layout
    from pfm.documents.application import passwords
    from pfm.ingestion.application import intake

    real = vault_layout.layout
    calls: list[int] = []

    def flaky(document: Any) -> Any:
        calls.append(1)
        if len(calls) == 1:
            raise vault_layout.Locked
        return vault_layout.DocumentLayout("email", text="nothing a reader knows")

    monkeypatch.setattr(vault_layout, "layout", flaky)
    monkeypatch.setattr(passwords, "try_unlock", lambda *a, **k: True)
    imp = intake.submit(actor, AUDIT, f09["locked.pdf"], "locked.pdf").imp
    assert len(calls) == 2 and reasons(imp) == ["format_unrecognised"]
    monkeypatch.setattr(vault_layout, "layout", real)


def test_reader_that_names_the_account_number_and_odd_extractions(
    submit: Any, hdfc: Any, actor: Any, monkeypatch: Any
) -> None:
    d = copy.deepcopy(gen.definition(KEY))
    d["key"] = "num.test"
    d["detect"]["markers"] = [{"pattern": "HDFC BANK LIMITED", "weight": 90}]
    d["fields"]["account_number"] = {
        "pattern": r"Account No: (?P<value>[X0-9]+)$",
        "type": "digits",
    }
    del d["fields"]["account_last4"]
    readers.register_builtin(d)
    try:
        imp = submit(gen.statement(KEY)).imp
        assert imp.reader_key == "num.test" and imp.state in ("ready", "needs_review")
        st = ExtractedStatement.objects.get(import_obj=imp)
        assert st.account_last4 == "1234"
        real = engine.run

        def wounded(definition: Any, layout: Any) -> Any:
            out = real(definition, layout)
            out.lines[0].amount = None
            out.fields["period_start"] = None
            out.lines[1].date = None
            out.problems.append("unreadable_amount:wounded")
            return out

        monkeypatch.setattr(engine, "run", wounded)
        again = posting.rerun(imp.id, AUDIT)
        assert "reader_needs_fix" in reasons(again)
        assert ExtractedStatement.objects.get(import_obj=imp).gate_status == "fail"
        # a household reader that misses lines is flagged
        monkeypatch.undo()
        household = copy.deepcopy(gen.definition(KEY))
        household["key"] = "house.test"
        household["detect"]["markers"] = [{"pattern": "HDFC BANK LIMITED", "weight": 95}]
        readers.submit(household, [imp.id], "owner", AUDIT)
        monkeypatch.setattr(engine, "run", wounded)
        flagged = posting.rerun(imp.id, AUDIT)
        assert flagged.reader_kind == "household"
        assert Reader.objects.get(key="house.test").status == "needs_fix"
    finally:
        readers._extra_builtins.clear()


def test_scanned_statement_goes_to_review(submit: Any, hdfc: Any, monkeypatch: Any) -> None:
    real = layouts.to_layout
    monkeypatch.setattr(
        layouts,
        "to_layout",
        lambda doc: dataclasses.replace(real(doc), scanned=True, min_confidence=88.5),
    )
    imp = submit(gen.statement(KEY)).imp
    assert "scanned_uncertain" in reasons(imp)
    assert ExtractedStatement.objects.get(import_obj=imp).min_confidence == Decimal("88.50")


def test_lines_outside_the_period_and_an_overlap_in_the_middle(
    submit: Any, hdfc: Any, actor: Any
) -> None:
    short = gen.statement(KEY, end=dt.date(2026, 10, 10))  # lines run to the 20th
    assert "lines_outside_period" in reasons(submit(short).imp)
    middle = gen.Statement(
        KEY,
        [gen.Txn(dt.date(2026, 11, d), f"NEFT X {d}", Decimal("5.00")) for d in (10, 11, 12)],
        Decimal("1000.00"),
        dt.date(2026, 11, 10),
        dt.date(2026, 11, 12),
    )
    posting.post_import(submit(middle, "mid.pdf").imp.id, actor, AUDIT)
    wide = gen.Statement(
        KEY,
        [gen.Txn(dt.date(2026, 11, d), f"NEFT Y {d}", Decimal("5.00")) for d in (2, 20)],
        Decimal("1000.00"),
        dt.date(2026, 11, 1),
        dt.date(2026, 11, 30),
    )
    assert "overlap_mismatch" in reasons(submit(wide, "wide.pdf").imp)


def test_two_typed_entries_make_an_ambiguous_match(
    submit: Any, hdfc: Any, owner_client: Any
) -> None:
    for _ in range(2):
        api_post(
            owner_client,
            "/transactions",
            {
                "kind": "expense",
                "date": "2026-10-05",
                "description": "ATM",
                "amount": inr("2000.00"),
                "from_account_id": hdfc["ledger_account_id"],
            },
        )
    imp = submit(gen.statement(KEY)).imp
    assert "duplicates_to_decide" in reasons(imp)
    assert ExtractedLine.objects.filter(import_obj=imp, dup_status="ambiguous").count() == 1
    assert not LineMatch.objects.filter(import_obj=imp).exists()


def test_evaluate_leaves_a_posted_import_alone(submit: Any, hdfc: Any, actor: Any) -> None:
    imp = submit(gen.statement(KEY)).imp
    posting.post_import(imp.id, actor, AUDIT)
    assert pipeline.evaluate(imp, AUDIT).state == "posted"


# ---- posting paths


def test_posting_guards_and_the_account_setting(submit: Any, hdfc: Any, actor: Any) -> None:
    from pfm.ledger.application import periods

    imp = submit(gen.statement(KEY)).imp
    with pytest.raises(posting.NotReady, match="needs a click"):
        posting.post_import(imp.id, actor, AUDIT, auto=True)
    Import.objects.filter(id=imp.id).update(account_id=None)
    with pytest.raises(posting.NotReady, match="Choose the account"):
        posting.post_import(imp.id, actor, AUDIT)
    Import.objects.filter(id=imp.id).update(account_id=uuid.UUID(hdfc["id"]))
    periods.set_locking(True, actor, AUDIT)
    periods.lock("2026-10", actor, AUDIT)
    with pytest.raises(posting.LockedMonth):
        posting.post_import(imp.id, actor, AUDIT)
    assert posting.auto_post(imp.id, actor).state == "ready"  # the refusal is swallowed
    periods.unlock("2026-10", "again", actor, AUDIT)
    posting.post_import(imp.id, actor, AUDIT)
    AccountImportSetting.objects.create(
        tenant_id=imp.tenant_id, account_id=uuid.UUID(hdfc["id"]), auto_post=False
    )
    nov = gen.statement(
        KEY,
        start=dt.date(2026, 11, 1),
        end=dt.date(2026, 11, 30),
        opening=str(gen.statement(KEY).closing),
    )
    assert submit(nov, "nov.pdf").imp.state == "ready"  # the owner chose one-click posting


def test_card_statement_posts_and_records_its_summary(
    owner_client: Any, folks: Any, actor: Any, household: Any, settings: Any
) -> None:
    settings.CELERY_TASK_ALWAYS_EAGER = True
    from pfm.ingestion.application import intake

    made = api_post(
        owner_client,
        "/financial-accounts",
        payload(
            folks,
            type="credit_card",
            institution_code="SLICE",
            nickname="Slice card",
            last4="1234",
            credit_limit=inr("100000.00"),
            opening_balance=inr("0.00"),
        ),
    )
    assert made.status_code == 201, made.json()
    seen: list[Any] = []
    card_summary.register(
        lambda a, s: card_summary.SummaryCheck(True), lambda a, s, d, e: seen.append((s, e))
    )
    try:
        key = "slice.credit_card.pdf"
        st = gen.statement(key)
        imp = intake.submit(actor, AUDIT, gen.render_pdf(st), "card.pdf").imp
        assert imp.state == "ready", reasons(imp)
        posting.post_import(imp.id, actor, AUDIT)
        summary, entries = seen[0]
        assert (
            summary.total_amount_due == st.closing
            and summary.previous_balance == st.previous
            and entries
        )
        # a card statement that continues an earlier one starts from its trimmed opening
        again = gen.statement(
            key, start=dt.date(2026, 11, 1), end=dt.date(2026, 11, 30), opening=str(st.closing)
        )
        second = intake.submit(actor, AUDIT, gen.render_pdf(again), "card2.pdf").imp
        assert second.state == "posted"
    finally:
        card_summary.clear()


def test_a_card_statement_posts_lines_it_bills_from_before_its_period(
    owner_client: Any, folks: Any, actor: Any, household: Any, settings: Any
) -> None:
    """A purchase posted a day late is billed on the next statement: it must still be posted,
    or the ledger drifts from the card's printed balance."""
    settings.CELERY_TASK_ALWAYS_EAGER = True
    from pfm.ingestion.application import intake
    from pfm.ingestion.application import review as review_steps

    made = api_post(
        owner_client,
        "/financial-accounts",
        payload(
            folks,
            type="credit_card",
            institution_code="SLICE",
            nickname="Slice card",
            last4="1234",
            credit_limit=inr("100000.00"),
            opening_balance=inr("0.00"),
        ),
    )
    assert made.status_code == 201, made.json()
    key = "slice.credit_card.pdf"
    lines = gen.sample_txns(dt.date(2026, 10, 1), 8)
    # the statement's own period starts after its first lines
    st = gen.Statement(
        key, lines, Decimal("60000.00"), dt.date(2026, 10, 5), dt.date(2026, 10, 31), "1234"
    )
    imp = intake.submit(actor, AUDIT, gen.render_pdf(st), "card.pdf").imp
    assert "lines_outside_period" in reasons(imp)
    review_steps.confirm(imp.id, "lines_outside_period", actor, AUDIT)
    posted = posting.post_import(imp.id, actor, AUDIT)
    rows = ExtractedLine.objects.filter(import_obj=posted)
    assert rows.count() == len(lines)
    assert not rows.filter(entry_id__isnull=True).exists()  # every billed line is in the ledger
    assert set(rows.values_list("dup_status", flat=True)) == {"new"}
    # ...dated inside the statement that bills it, with the printed date kept in its source
    from pfm.ledger.infrastructure.models import JournalEntry

    entries = JournalEntry.objects.filter(id__in=rows.values_list("entry_id", flat=True))
    assert all(dt.date(2026, 10, 5) <= e.entry_date <= dt.date(2026, 10, 31) for e in entries)
    early = [e for e in entries if "printed_date" in (e.source_ref or {})]
    assert early and all(e.entry_date == dt.date(2026, 10, 5) for e in early)
    statement_id = posted.statement_id
    from pfm.accounts.infrastructure.models import ClearedMark

    assert ClearedMark.objects.filter(statement_id=statement_id).count() == len(lines)


def test_a_module_kind_without_its_reader_and_an_undo_without_a_statement(
    actor: Any, household: Any, settings: Any
) -> None:
    from pfm.ingestion.application import intake

    settings.CELERY_TASK_ALWAYS_EAGER = True
    kinds.clear()
    definition = {
        "schema_version": 1,
        "key": "k.sample",
        "name": "k",
        "institution_code": None,
        "statement_type": "document",
        "document_kind": "k_kind",
        "input": "pdf",
        "detect": {"min_score": 10, "markers": [{"pattern": "HDFC", "weight": 10}]},
        "fields": {},
        "conventions": {
            "date_formats": ["DD/MM/YY"],
            "amount": {"thousands": ",", "decimal": ".", "negative": "minus"},
        },
    }
    kinds.register_statement_kind(
        "k_kind", [definition], lambda ex: kinds.GateResult(True), lambda ex, i: None
    )
    try:
        imp = intake.submit(
            actor, AUDIT, gen.render_pdf(gen.statement(KEY)), "k.pdf", kind="k_kind"
        ).imp
        Import.objects.filter(id=imp.id).update(reader_key="gone")
        with pytest.raises(posting.NotReady, match="not available"):
            posting.post_import(imp.id, actor, AUDIT)
        Import.objects.filter(id=imp.id).update(reader_key="k.sample")
        assert posting.post_import(imp.id, actor, AUDIT).state == "posted"
        assert posting.undo_import(imp.id, actor, AUDIT, "changed my mind").state == "undone"
    finally:
        kinds.clear()
        readers._extra_builtins.clear()


# ---- readers and readings


def test_reader_lookup_and_rejections(submit: Any, hdfc: Any, actor: Any) -> None:
    imp = submit(gen.statement(KEY)).imp
    d = copy.deepcopy(gen.definition(KEY))
    d["key"] = "mine.pdf"
    reader = readers.submit(d, [imp.id], "owner", AUDIT)
    assert readers.household("sheet") == [] and len(readers.household("pdf")) == 1
    assert readers.definition_of("mine.pdf").kind == "household"  # type: ignore[union-attr]
    assert readers.definition_of("mine.pdf", 1).version == 1  # type: ignore[union-attr]
    assert readers.definition_of("nothing") is None
    assert readers.definition_of(KEY).kind == "builtin"  # type: ignore[union-attr]
    with pytest.raises(readers.ReaderRejected, match="at least one"):
        readers.submit(d, [], "owner", AUDIT)
    with pytest.raises(NotVisible):
        readers.check_sample(d, uuid.uuid4())
    other = copy.deepcopy(d)
    other["detect"]["markers"] = [{"pattern": "NOT ON THE PAGE", "weight": 10}]
    assert readers.check_sample(other, imp.id).first_failure.startswith("The detection")  # type: ignore[union-attr]
    wrong = copy.deepcopy(d)
    wrong["table"]["columns"][2]["x1"] = wrong["table"]["columns"][2]["x0"] + 0.01
    sample = readers.check_sample(wrong, imp.id)
    assert not sample.passed and sample.first_failure
    broken = {"schema_version": 1}
    assert readers.validate(broken, [imp.id])["schema_errors"]
    with pytest.raises(readers.ReaderRejected, match="not valid"):
        readers.submit(broken, [imp.id], "owner", AUDIT)
    with pytest.raises(readers.ReaderRejected, match="Nothing was saved"):
        readers.submit(wrong, [imp.id], "owner", AUDIT)
    with pytest.raises(NotVisible):
        readers.submit(d, [imp.id], "owner", AUDIT, reader_id=uuid.uuid4())
    changed_key = copy.deepcopy(d)
    changed_key["key"] = "other.key"
    with pytest.raises(Conflict):
        readers.submit(changed_key, [imp.id], "owner", AUDIT, reader_id=reader.id)
    with pytest.raises(NotVisible):
        readers.retire(uuid.uuid4(), AUDIT)


def test_a_nondeterministic_reader_is_refused(submit: Any, hdfc: Any, monkeypatch: Any) -> None:
    imp = submit(gen.statement(KEY)).imp
    d = copy.deepcopy(gen.definition(KEY))
    real = engine.run
    counter = {"n": 0}

    def drifting(definition: Any, layout: Any) -> Any:
        out = real(definition, layout)
        counter["n"] += 1
        if counter["n"] % 2 == 0:
            out.lines[0].narration += "!"
        return out

    monkeypatch.setattr(engine, "run", drifting)
    result = readers.check_sample(d, imp.id)
    assert not result.deterministic and "twice" in (result.first_failure or "")


def test_read_document_skips_readers_that_do_not_detect(household: Any, store_pdf: Any) -> None:
    base = {
        "schema_version": 1,
        "key": "w.one",
        "name": "w",
        "institution_code": None,
        "statement_type": "document",
        "document_kind": "warranty",
        "input": "pdf",
        "detect": {"min_score": 10, "markers": [{"pattern": "NO SUCH TEXT", "weight": 10}]},
        "fields": {"holder_name": {"pattern": "Customer: (?P<value>.+)$", "type": "text"}},
        "conventions": {
            "date_formats": ["DD/MM/YY"],
            "amount": {"thousands": ",", "decimal": ".", "negative": "minus"},
        },
    }
    readings.register_builtin(base)
    try:
        doc = store_pdf(gen.statement(KEY))
        with pytest.raises(readings.NoReader):
            readings.read_document(doc.id, "warranty")
    finally:
        readers._extra_builtins.clear()


# ---- small helpers


def test_review_and_runner_edges(submit: Any, hdfc: Any, actor: Any, monkeypatch: Any) -> None:
    imp = submit(gen.statement(KEY, last4="9999")).imp  # waits for an account
    item = reviews.open_item(imp, "account_needed", {"a": 1}, AUDIT)
    same = reviews.open_item(imp, "account_needed", {"a": 1}, AUDIT)
    assert item.id == same.id


def test_decide_with_an_unknown_choice(
    submit: Any, hdfc: Any, actor: Any, owner_client: Any
) -> None:
    api_post(
        owner_client,
        "/transactions",
        {
            "kind": "expense",
            "date": "2026-10-05",
            "description": "ATM",
            "amount": inr("2000.00"),
            "from_account_id": hdfc["ledger_account_id"],
        },
    )
    imp = submit(gen.statement(KEY)).imp
    match = LineMatch.objects.get(import_obj=imp)
    with pytest.raises(Problem, match="confirm or reject"):
        review.decide_match(imp.id, match.id, "maybe", actor, AUDIT)


def test_runner_without_an_owner(submit: Any, hdfc: Any, monkeypatch: Any) -> None:
    imp = submit(gen.statement(KEY)).imp
    monkeypatch.setattr(runner, "owner_actor", lambda: None)
    Import.objects.filter(id=imp.id).update(state="received")
    assert runner.process(imp.id).state == "ready"


def test_alternative_flag_marker_is_ignored() -> None:
    d = gen.definition("slice.credit_card.pdf")
    d["table"]["line_regex"] = (
        r"^(?P<date>\S+) (?P<narration>.+?) (?P<amount>[\d.]+) (?P<drcr>\w+)$"
    )
    d["conventions"]["amount"]["negative"] = "debit_credit_flag"
    from pfm.ingestion.domain.layout import Layout, Line

    out = engine.run(
        d,
        Layout(
            "pdf", (Line("Transaction details", page=1), Line("01/10/2026 SHOP 10.00 XX", page=1))
        ),
    )
    assert out.lines[0].direction is None

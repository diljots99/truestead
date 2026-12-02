"""Quickstart scenarios 2 and 3: failing statements post nothing; nothing counts twice."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from pfm.common.problems import Problem
from pfm.ingestion.application import corrections, posting, review
from pfm.ingestion.infrastructure.models import ExtractedLine, ExtractedStatement, Import, LineMatch
from pfm.ledger.infrastructure.models import JournalEntry
from tests.integration.ingestion.conftest import AUDIT
from tests.unit.ingestion.samples import gen

pytestmark = pytest.mark.django_db
KEY = "hdfc.bank_account.pdf"


def reasons(imp: Import) -> list[str]:
    return sorted(imp.review_items.filter(state="open").values_list("reason", flat=True))


def long_statement(rows: int = 70) -> Any:
    txns = []
    for i in range(rows):
        day = dt.date(2026, 10, 1) + dt.timedelta(days=i * 29 // rows)
        txns.append(gen.Txn(day, f"NEFT PAYMENT {i:03d}", Decimal("10.00") + i, Decimal(0)))
    return gen.Statement(
        KEY, txns, Decimal("90000.00"), dt.date(2026, 10, 1), dt.date(2026, 10, 31)
    )


def test_one_wrong_amount_goes_to_review_and_a_correction_clears_it(
    submit: Any, hdfc: Any, actor: Any
) -> None:
    st = gen.statement(KEY)
    st.rows[2]["txn"] = gen.Txn(
        st.rows[2]["txn"].day, "UPI/DR/223456789012/Chai Stall/SBI/chai@oksbi", Decimal("41.00")
    )
    imp = submit(st).imp
    assert imp.state == "needs_review" and reasons(imp) == ["gate_failed"]
    st_row = ExtractedStatement.objects.get(import_obj=imp)
    assert st_row.gate_status == "fail" and st_row.gate_break_ordinal == 3
    with pytest.raises(Exception, match="review"):
        posting.post_import(imp.id, actor, AUDIT)
    assert not JournalEntry.objects.filter(source_type="document").exists()
    line = ExtractedLine.objects.get(import_obj=imp, ordinal=3)
    fixed = corrections.correct(
        imp.id, {"amount": "40.00"}, "misread digit", actor, AUDIT, line_id=line.id
    )
    assert fixed.state == "ready" and reasons(fixed) == []
    assert imp.corrections.get().before == "41.0000" or imp.corrections.get().before.startswith(
        "41"
    )
    posting.post_import(imp.id, actor, AUDIT)
    assert JournalEntry.objects.filter(source_ref__import_id=str(imp.id)).count() == 8


def test_a_missing_page_is_named(submit: Any, hdfc: Any) -> None:
    imp = submit(long_statement(), render={"drop_page": 2}).imp
    assert reasons(imp) == ["gate_failed"]
    assert ExtractedStatement.objects.get(import_obj=imp).gate_break_ordinal == 35


def test_locked_month_blocks_posting_and_rolls_back(
    submit: Any, hdfc: Any, actor: Any, household: Any
) -> None:
    from pfm.ledger.application import periods

    periods.set_locking(True, actor, AUDIT)
    periods.lock("2026-10", actor, AUDIT)
    imp = submit(gen.statement(KEY)).imp
    assert reasons(imp) == ["locked_period"]
    with pytest.raises(Problem):
        posting.post_import(imp.id, actor, AUDIT)
    assert not JournalEntry.objects.filter(source_type="document").exists()


def test_crash_while_posting_leaves_nothing(
    submit: Any, hdfc: Any, actor: Any, monkeypatch: Any
) -> None:
    from pfm.ledger.application import ingestion_port

    imp = submit(gen.statement(KEY)).imp
    real = ingestion_port.post_lines

    def boom(*a: Any, **k: Any) -> Any:
        real(*a, **k)
        raise RuntimeError("crash after the entries were written")

    monkeypatch.setattr(ingestion_port, "post_lines", boom)
    with pytest.raises(RuntimeError):
        posting.post_import(imp.id, actor, AUDIT)
    monkeypatch.undo()
    assert not JournalEntry.objects.filter(source_type="document").exists()
    assert Import.objects.get(id=imp.id).state == "ready"
    assert posting.post_import(imp.id, actor, AUDIT).state == "posted"


def test_overlapping_statement_posts_only_the_new_part(submit: Any, hdfc: Any, actor: Any) -> None:
    first = gen.statement(KEY, count=5, end=dt.date(2026, 10, 5))
    posting.post_import(submit(first).imp.id, actor, AUDIT)
    wider = gen.statement(KEY)  # the same five lines plus three later ones, whole month
    imp = submit(wider, "wider.pdf").imp
    st = ExtractedStatement.objects.get(import_obj=imp)
    assert (st.trimmed_start, st.trimmed_end) == (dt.date(2026, 10, 6), dt.date(2026, 10, 31))
    assert st.trimmed_opening == first.closing
    lines = ExtractedLine.objects.filter(import_obj=imp)
    assert lines.filter(dup_status="already_imported").count() == 5
    assert lines.filter(dup_status="new").count() == 3
    assert imp.state == "posted"  # verified, decision-free, not the first statement
    assert JournalEntry.objects.filter(source_type="document").count() == 8  # the union, once


def test_the_same_statement_again_is_a_duplicate(submit: Any, hdfc: Any, actor: Any) -> None:
    posting.post_import(submit(gen.statement(KEY)).imp.id, actor, AUDIT)
    again = submit(gen.statement(KEY, last4="1234"), "copy.pdf", render={})
    assert again.created is False
    other = gen.statement(KEY)
    other.txns.append(gen.Txn(dt.date(2026, 10, 30), "ZZ", Decimal("1.00")))
    reissued = gen.Statement(KEY, other.txns[:-1], other.opening, other.start, other.end)
    # a re-issued file with different bytes but the same lines: every line already imported
    data = gen.render_pdf(reissued)
    from pfm.ingestion.application import intake

    imp = intake.submit(actor, AUDIT, data + b"\n% re-issued", "reissue.pdf").imp
    assert imp.state == "duplicate"


def test_same_day_identical_payments_are_both_kept(submit: Any, hdfc: Any, actor: Any) -> None:
    day = dt.date(2026, 10, 3)
    txns = [gen.Txn(day, "UPI/DR/123456789012/Chai Stall/SBI/chai@oksbi", Decimal("40.00"))] * 2
    st = gen.Statement(KEY, txns, Decimal("10000.00"), dt.date(2026, 10, 1), dt.date(2026, 10, 31))
    imp = submit(st).imp
    sigs = list(
        ExtractedLine.objects.filter(import_obj=imp).values_list("line_signature", flat=True)
    )
    assert len(set(sigs)) == 2
    posting.post_import(imp.id, actor, AUDIT)
    assert JournalEntry.objects.filter(source_ref__import_id=str(imp.id)).count() == 2


def test_manual_entry_is_a_proposal_the_owner_confirms(
    submit: Any, hdfc: Any, actor: Any, owner_client: Any
) -> None:
    from tests.integration.accounts.conftest import inr, post

    typed = post(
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
    assert typed.status_code == 201
    imp = submit(gen.statement(KEY)).imp
    assert imp.state == "needs_review" and reasons(imp) == ["duplicates_to_decide"]
    match = LineMatch.objects.get(import_obj=imp)
    assert match.state == "proposed" and match.kind == "manual"
    done = review.decide_match(imp.id, match.id, "confirm", actor, AUDIT)
    assert done.state == "ready"
    posted = posting.post_import(imp.id, actor, AUDIT)
    entries = JournalEntry.objects.filter(source_ref__import_id=str(imp.id)).count()
    assert posted.state == "posted" and entries == 7  # the typed ATM entry is not posted again
    from pfm.ledger.infrastructure.models import EntryStatus

    assert EntryStatus.objects.filter(entry_id=typed.json()["id"], status="Verified").exists()


def test_rejecting_a_proposal_posts_the_line_as_new(
    submit: Any, hdfc: Any, actor: Any, owner_client: Any
) -> None:
    from tests.integration.accounts.conftest import inr, post

    post(
        owner_client,
        "/transactions",
        {
            "kind": "expense",
            "date": "2026-10-06",
            "description": "ATM",
            "amount": inr("2000.00"),
            "from_account_id": hdfc["ledger_account_id"],
        },
    )
    imp = submit(gen.statement(KEY)).imp
    match = LineMatch.objects.get(import_obj=imp)
    review.decide_match(imp.id, match.id, "reject", actor, AUDIT)
    posted = posting.post_import(imp.id, actor, AUDIT)
    assert JournalEntry.objects.filter(source_ref__import_id=str(imp.id)).count() == 8
    assert posted.state == "posted"


def test_confirm_a_balance_gap(submit: Any, hdfc: Any, actor: Any) -> None:
    posting.post_import(submit(gen.statement(KEY)).imp.id, actor, AUDIT)
    nov = gen.statement(KEY, start=dt.date(2026, 11, 1), end=dt.date(2026, 11, 30), opening="1.00")
    imp = submit(nov, "nov.pdf").imp
    assert reasons(imp) == ["opening_gap"]
    assert ExtractedStatement.objects.get(import_obj=imp).opening_gap is not None
    done = review.confirm(imp.id, "opening_gap", actor, AUDIT)
    assert done.state == "ready"

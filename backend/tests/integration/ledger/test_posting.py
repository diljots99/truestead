"""PostingService (T032): validated, atomic, audited posting with Inferred status."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.db import DatabaseError

from pfm.audit.application.services import AuditActor
from pfm.audit.infrastructure.models import AuditRecord
from pfm.common.money import Money
from pfm.common.problems import Problem, UnbalancedEntry
from pfm.ledger.application import posting
from pfm.ledger.application.posting import PostingContext, db_problem, rule_problem
from pfm.ledger.domain.entries import EntryDraft, FutureDatedEntry, Line, Side, Unbalanced
from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import JournalEntry, JournalLine

pytestmark = pytest.mark.django_db
CTX = PostingContext(actor=AuditActor("user", "1"))


def draft(
    accounts: dict[str, Any],
    debit: str = "450.00",
    credit: str = "450.00",
    date: dt.date = dt.date(2026, 11, 3),
) -> EntryDraft:
    return EntryDraft(
        date,
        "Groceries",
        "expense",
        (
            Line(accounts["expenses"].id, Side.DEBIT, Money(debit), "INR"),
            Line(accounts["hdfc"].id, Side.CREDIT, Money(credit), "INR"),
        ),
    )


def test_post_records_entry_lines_status_and_audit(accounts: dict[str, Any]) -> None:
    entry = posting.post(draft(accounts), CTX)
    assert entry.state == "posted" and entry.posted_by == "1"
    assert JournalLine.objects.filter(entry=entry).count() == 2
    assert repositories.current_status(entry.id) == "Inferred"
    assert entry.source_ref["type"] == "owner_entry"
    assert AuditRecord.objects.filter(action="post", object_id=str(entry.id)).exists()


def test_unbalanced_is_refused_and_nothing_is_recorded(accounts: dict[str, Any]) -> None:
    with pytest.raises(UnbalancedEntry) as info:
        posting.post(draft(accounts, "1000.00", "900.00"), CTX)
    assert info.value.extra["difference"] == "100.00"
    assert JournalEntry.objects.count() == 0


def test_future_dated_refused_against_household_today(accounts: dict[str, Any]) -> None:
    with pytest.raises(Problem) as info:
        posting.post(draft(accounts, date=dt.date(2026, 12, 1)), CTX)
    assert info.value.code == "future_dated"


def test_draft_can_be_saved_unbalanced_and_posted_later(accounts: dict[str, Any]) -> None:
    unbalanced = draft(accounts, "1000.00", "900.00")
    entry = posting.save_draft(unbalanced, CTX)
    assert entry.state == "draft"
    with pytest.raises(UnbalancedEntry):
        posting.post_draft(entry, unbalanced, CTX)
    fixed = draft(accounts)
    repositories.replace_draft_lines(entry, fixed.lines)
    assert posting.post_draft(entry, fixed, CTX).state == "posted"


def test_database_refusal_becomes_a_problem(accounts: dict[str, Any], monkeypatch: Any) -> None:
    def boom() -> None:
        raise DatabaseError("unbalanced_entry: posted entry x does not balance")

    monkeypatch.setattr(repositories, "check_constraints_now", boom)
    with pytest.raises(Problem) as info:
        posting.post(draft(accounts), CTX)
    assert info.value.code == "unbalanced_entry"


def test_db_problem_codes() -> None:
    assert db_problem(DatabaseError("posted_immutable: no")).status == 409
    assert db_problem(DatabaseError("period_locked: no")).code == "period_locked"
    assert db_problem(DatabaseError("something odd")).code == "invalid_entry"
    assert db_problem(DatabaseError("weird: thing")).code == "invalid_entry"


def test_rule_problem_codes() -> None:
    assert rule_problem(Unbalanced("x", difference="1.00")).code == "unbalanced_entry"
    p = rule_problem(FutureDatedEntry("later"))
    assert p.code == "future_dated" and p.title == "The entry breaks a ledger rule"

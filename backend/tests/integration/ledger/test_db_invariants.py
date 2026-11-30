"""T015: the database itself enforces the ledger rules, even against raw SQL as the app role."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from django.db import DatabaseError, IntegrityError, connection, transaction

from pfm.ledger.infrastructure import repositories
from pfm.ledger.infrastructure.models import JournalEntry, JournalLine

pytestmark = pytest.mark.django_db


def make_entry(
    accounts: dict[str, Any], debit: str = "450.00", credit: str = "450.00", state: str = "draft"
) -> JournalEntry:
    entry = JournalEntry.objects.create(
        entry_date=dt.date(2026, 11, 3),
        description="Groceries",
        kind="expense",
        source_type="owner_entry",
        created_by="t",
    )
    JournalLine.objects.create(
        entry=entry,
        line_no=1,
        ledger_account=accounts["expenses"],
        side="D",
        amount=debit,
        currency="INR",
    )
    JournalLine.objects.create(
        entry=entry,
        line_no=2,
        ledger_account=accounts["hdfc"],
        side="C",
        amount=credit,
        currency="INR",
    )
    if state == "posted":
        repositories.mark_posted(entry, posted_by="t", posted_at=dt.datetime.now(dt.UTC))
    return entry


def commit_check() -> None:
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")


def test_balanced_entry_posts(accounts: dict[str, Any]) -> None:
    make_entry(accounts, state="posted")
    commit_check()


def test_unbalanced_posted_entry_rejected_at_commit(accounts: dict[str, Any]) -> None:
    with pytest.raises(DatabaseError, match="unbalanced_entry"), transaction.atomic():
        make_entry(accounts, debit="1000.00", credit="900.00", state="posted")
        commit_check()


def test_unbalanced_draft_is_allowed(accounts: dict[str, Any]) -> None:
    make_entry(accounts, debit="1000.00", credit="900.00")
    commit_check()


def test_posted_entry_with_one_line_rejected(accounts: dict[str, Any]) -> None:
    with pytest.raises(DatabaseError, match="at least two"), transaction.atomic():
        entry = JournalEntry.objects.create(
            entry_date=dt.date(2026, 11, 3),
            description="x",
            kind="expense",
            source_type="owner_entry",
            created_by="t",
        )
        JournalLine.objects.create(
            entry=entry,
            line_no=1,
            ledger_account=accounts["hdfc"],
            side="D",
            amount="1",
            currency="INR",
        )
        repositories.mark_posted(entry, posted_by="t", posted_at=dt.datetime.now(dt.UTC))
        commit_check()


def test_amount_must_be_positive(accounts: dict[str, Any]) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        make_entry(accounts, debit="0", credit="0")


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE journal_entry SET description = 'changed' WHERE id = %s",
        "UPDATE journal_entry SET entry_date = '2026-01-01' WHERE id = %s",
        "UPDATE journal_entry SET state = 'draft' WHERE id = %s",
    ],
)
def test_posted_entry_cannot_be_updated(accounts: dict[str, Any], sql: str) -> None:
    entry = make_entry(accounts, state="posted")
    with pytest.raises(DatabaseError, match="posted_immutable"), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(sql, [str(entry.id)])


def test_posted_lines_cannot_be_changed_or_added(accounts: dict[str, Any]) -> None:
    entry = make_entry(accounts, state="posted")
    with pytest.raises(DatabaseError, match="posted_immutable"), transaction.atomic():
        JournalLine.objects.filter(entry=entry, line_no=1).update(amount="1.00")
    with pytest.raises(DatabaseError, match="posted_immutable"), transaction.atomic():
        JournalLine.objects.create(
            entry=entry,
            line_no=3,
            ledger_account=accounts["hdfc"],
            side="D",
            amount="1",
            currency="INR",
        )


def test_line_cannot_be_moved_out_of_a_posted_entry(accounts: dict[str, Any]) -> None:
    posted = make_entry(accounts, state="posted")
    draft = make_entry(accounts)
    line = JournalLine.objects.get(entry=draft, line_no=1)
    # Moving a draft line into a posted entry is refused as well.
    with pytest.raises(DatabaseError, match="posted_immutable"), transaction.atomic():
        JournalLine.objects.filter(id=line.id).update(entry=posted, line_no=9)


def test_app_role_has_no_delete_privilege(accounts: dict[str, Any]) -> None:
    entry = make_entry(accounts)
    for table, col in (("journal_line", "entry_id"), ("journal_entry", "id")):
        with pytest.raises(DatabaseError, match="permission denied"), transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(f"DELETE FROM {table} WHERE {col} = %s", [str(entry.id)])


def test_drafts_are_discarded_through_the_owner_function(accounts: dict[str, Any]) -> None:
    entry = make_entry(accounts)
    assert repositories.discard_draft(entry.id) is True
    assert not JournalEntry.objects.filter(id=entry.id).exists()
    assert repositories.discard_draft(entry.id) is False


def test_posted_entries_cannot_be_discarded(accounts: dict[str, Any]) -> None:
    entry = make_entry(accounts, state="posted")
    with pytest.raises(DatabaseError, match="only drafts"), transaction.atomic():
        repositories.discard_draft(entry.id)


def test_draft_lines_can_be_replaced_but_not_posted_ones(accounts: dict[str, Any]) -> None:
    from pfm.common.money import Money
    from pfm.ledger.domain.entries import Line, Side

    entry = make_entry(accounts)
    new = [
        Line(accounts["expenses"].id, Side.DEBIT, Money("540"), "INR"),
        Line(accounts["hdfc"].id, Side.CREDIT, Money("540"), "INR"),
    ]
    repositories.replace_draft_lines(entry, new)
    assert sorted(JournalLine.objects.filter(entry=entry).values_list("amount", flat=True)) == [
        540,
        540,
    ]
    posted = make_entry(accounts, state="posted")
    with pytest.raises(DatabaseError, match="only a draft"), transaction.atomic():
        repositories.replace_draft_lines(posted, new)


def test_an_entry_can_be_reversed_only_once(accounts: dict[str, Any]) -> None:
    original = make_entry(accounts, state="posted")
    kwargs = {
        "entry_date": dt.date(2026, 11, 4),
        "description": "Reversal",
        "kind": "reversal",
        "source_type": "owner_entry",
        "created_by": "t",
        "reverses_entry": original,
    }
    JournalEntry.objects.create(**kwargs)
    with pytest.raises(IntegrityError), transaction.atomic():
        JournalEntry.objects.create(**kwargs)


def test_entry_status_is_append_only(accounts: dict[str, Any]) -> None:
    entry = make_entry(accounts, state="posted")
    status = repositories.add_status(
        entry, "Inferred", "owner entry", recorded_by="t", recorded_at=dt.datetime.now(dt.UTC)
    )
    with pytest.raises(DatabaseError), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(
                "UPDATE entry_status SET status = 'Verified' WHERE id = %s", [str(status.id)]
            )
    assert repositories.current_status(entry.id) == "Inferred"

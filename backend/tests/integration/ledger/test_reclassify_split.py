"""T010: one line moved to N targets, atomically, linked, Derived."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from pfm.audit.application.services import AuditActor
from pfm.common.money import Money
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import actor_for
from pfm.ledger.application import accounts_port
from pfm.ledger.application.reclassification import (
    SplitTarget,
    WrongReclassification,
    reclassify_split,
)
from pfm.ledger.infrastructure.models import (
    Category,
    EntryLink,
    JournalEntry,
    JournalLine,
    LedgerAccount,
)
from tests.integration.cards.conftest import tx
from tests.integration.loans import conftest as loans_conftest

pytestmark = pytest.mark.django_db
folks = loans_conftest.folks
bank = loans_conftest.bank


def setup(household: Any, owner_client: Any, bank: dict[str, Any]) -> tuple[Any, Any, Any, Any]:
    actor = actor_for(household["owner"].pk)
    audit = AuditActor("user", str(household["owner"].pk), "api", "")
    made = tx(
        owner_client, "expense", "2026-06-05", "100.00", from_account_id=bank["ledger_account_id"]
    )
    entry = JournalEntry.objects.get(id=made.get("id") or made["entry_id"])
    line = JournalLine.objects.get(entry=entry, side="D")
    return actor, accounts_port.derived_context(audit, "t"), entry, line


def test_split_moves_one_line_to_many_and_links(
    household: Any, owner_client: Any, bank: dict[str, Any]
) -> None:
    actor, ctx, entry, line = setup(household, owner_client, bank)
    expense = LedgerAccount.objects.get(code="SYS-HOUSEHOLD-EXPENSES")
    asset = LedgerAccount.objects.create(code="A-1", name="Pending", type="asset")
    cat = Category.objects.filter(kind="expense", is_uncategorised=False).first()
    new = reclassify_split(
        entry,
        line.line_no,
        [SplitTarget(expense.id, Money("30.00"), cat), SplitTarget(asset.id, Money("70.00"))],
        "split",
        actor,
        ctx,
    )
    assert JournalLine.objects.filter(entry=new).count() == 3
    assert EntryLink.objects.filter(from_entry=new, to_entry=entry).exists()
    assert new.state == "posted"


def test_split_refusals(
    household: Any, owner_client: Any, bank: dict[str, Any], monkeypatch: Any
) -> None:
    actor, ctx, entry, line = setup(household, owner_client, bank)
    expense = LedgerAccount.objects.get(code="SYS-HOUSEHOLD-EXPENSES")
    one = [SplitTarget(expense.id, Money("100.00"))]
    with pytest.raises(Problem):
        reclassify_split(entry, line.line_no, one, " ", actor, ctx)
    with pytest.raises(Problem):
        reclassify_split(entry, line.line_no, [], "x", actor, ctx)
    with pytest.raises(NotVisible):
        reclassify_split(entry, 99, one, "x", actor, ctx)
    with pytest.raises(Problem):
        reclassify_split(
            entry, line.line_no, [SplitTarget(expense.id, Money("99.00"))], "x", actor, ctx
        )
    with pytest.raises(NotVisible):
        reclassify_split(
            entry, line.line_no, [SplitTarget(uuid.uuid4(), Money("100.00"))], "x", actor, ctx
        )
    closed = LedgerAccount.objects.create(code="A-2", name="Old", type="asset", state="closed")
    with pytest.raises(WrongReclassification):
        reclassify_split(
            entry, line.line_no, [SplitTarget(closed.id, Money("100.00"))], "x", actor, ctx
        )
    usd = LedgerAccount.objects.create(code="A-3", name="Dollars", type="asset", currency="USD")
    with pytest.raises(WrongReclassification):
        reclassify_split(
            entry, line.line_no, [SplitTarget(usd.id, Money("100.00"))], "x", actor, ctx
        )
    entry.state = "draft"
    with pytest.raises(Conflict):
        reclassify_split(entry, line.line_no, one, "x", actor, ctx)
    entry.state = "posted"
    from pfm.ledger.application import reclassification

    monkeypatch.setattr(reclassification, "settled_entry_ids", lambda ids: set(ids))
    with pytest.raises(Conflict):
        reclassify_split(entry, line.line_no, one, "x", actor, ctx)


def test_the_old_lines_category_reverses_with_it(
    household: Any, owner_client: Any, bank: dict[str, Any]
) -> None:
    from pfm.ledger.application import categories
    from pfm.ledger.infrastructure.models import CategoryTag

    actor, ctx, entry, line = setup(household, owner_client, bank)
    cat = Category.objects.filter(kind="expense", is_uncategorised=False).first()
    categories.tag_line(line, cat, source=CategoryTag.Source.OWNER, actor=ctx.actor)
    expense = LedgerAccount.objects.get(code="SYS-HOUSEHOLD-EXPENSES")
    new = reclassify_split(
        entry, line.line_no, [SplitTarget(expense.id, Money("100.00"))], "move", actor, ctx
    )
    first = JournalLine.objects.get(entry=new, line_no=1)
    assert categories.current_tags([first.id])[first.id].category_id == cat.id

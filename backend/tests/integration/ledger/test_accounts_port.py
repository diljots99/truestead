"""T011: the ledger port F02 uses; plus the F02 ledger extensions (system accounts, categories,
payment references, unlink rows)."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import pytest
from django.db import DatabaseError, transaction

from pfm.audit.application.services import AuditActor
from pfm.common.money import Money
from pfm.common.problems import NotVisible, Problem
from pfm.identity.application.membership import actor_for
from pfm.ledger.application import accounts_port as port
from pfm.ledger.application import links, queries, transactions
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.infrastructure.models import (
    Category,
    EntryLink,
    EntryReference,
    JournalEntry,
    LedgerAccount,
    LedgerAccountParty,
)

pytestmark = pytest.mark.django_db


def post_expense(
    household: Any, account: LedgerAccount, amount: str, date: str, **kw: Any
) -> JournalEntry:
    audit = AuditActor("user", str(household["owner"].pk), "api", "")
    return transactions.record(
        transactions.TransactionRequest(
            kind="expense",
            date=dt.date.fromisoformat(date),
            description="x",
            amount=Money(amount),
            from_account_id=account.id,
            **kw,
        ),
        actor_for(household["owner"].pk),
        PostingContext(actor=audit),
    )


def test_create_backing_account_makes_an_asset_or_a_liability(household: Any) -> None:
    ref = uuid.uuid4()
    asset = port.create_backing_account(
        name="Savings", type="asset", currency="INR", external_ref=ref
    )
    card = port.create_backing_account(
        name="Card", type="liability", currency="INR", external_ref=uuid.uuid4()
    )
    row = LedgerAccount.objects.get(id=asset.id)
    assert row.external_ref == ref and row.type == "asset" and row.state == "active"
    assert card.type == "liability"
    assert port.get_account(asset.id).name == "Savings"
    with pytest.raises(Problem, match="asset or a liability"):
        port.create_backing_account(
            name="Bad", type="expense", currency="INR", external_ref=uuid.uuid4()
        )
    with pytest.raises(NotVisible):
        port.get_account(uuid.uuid4())
    port.rename_account(asset.id, "Savings (main)")
    assert port.get_account(asset.id).name == "Savings (main)"


def test_set_parties_replaces_the_links_and_one_person_gets_one_link(
    household: Any, accounts: dict[str, Any]
) -> None:
    a, b, c = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    port.set_parties(accounts["hdfc"].id, holders=[a, b], responsible=[b, c])
    rows = {
        r.person_id: r.relation
        for r in LedgerAccountParty.objects.filter(ledger_account=accounts["hdfc"])
    }
    assert rows == {a: "holder", b: "holder", c: "responsible"}
    port.set_parties(accounts["hdfc"].id, holders=[c], responsible=[])
    rows = {
        r.person_id: r.relation
        for r in LedgerAccountParty.objects.filter(ledger_account=accounts["hdfc"])
    }
    assert rows == {c: "holder"}


def test_batched_balances_equal_the_per_account_balance(
    household: Any, accounts: dict[str, Any]
) -> None:
    post_expense(household, accounts["hdfc"], "100.00", "2026-11-01")
    post_expense(household, accounts["icici"], "40.00", "2026-11-02")
    post_expense(household, accounts["hdfc"], "10.00", "2026-11-20")
    every = [a.id for a in LedgerAccount.objects.all()]
    batch = port.balances(every, None)
    for account in LedgerAccount.objects.all():
        assert batch[account.id] == queries.account_balance(account), account.code
    assert batch[accounts["hdfc"].id].as_string() == "-110.00"
    early = port.balances([accounts["hdfc"].id], dt.date(2026, 11, 10))
    assert early[accounts["hdfc"].id].as_string() == "-100.00"
    assert port.balances([], None) == {}


def test_lines_in_range_returns_only_posted_lines_inside_the_range(
    household: Any, accounts: dict[str, Any]
) -> None:
    post_expense(household, accounts["hdfc"], "100.00", "2026-11-01")
    post_expense(household, accounts["hdfc"], "20.00", "2026-11-10")
    post_expense(household, accounts["hdfc"], "30.00", "2026-11-20")
    post_expense(household, accounts["hdfc"], "99.00", "2026-11-15", post=False)  # a draft
    lines = port.lines_in_range(accounts["hdfc"].id, dt.date(2026, 11, 5), dt.date(2026, 11, 20))
    assert [(ln.entry_date.isoformat(), ln.amount.as_string(), ln.side) for ln in lines] == [
        ("2026-11-10", "20.00", "C"),
        ("2026-11-20", "30.00", "C"),
    ]
    everything = port.lines_in_range(accounts["hdfc"].id, None, None)
    assert len(everything) == 3 and everything[0].description == "x"


def test_closing_and_reopening_a_ledger_account(household: Any, accounts: dict[str, Any]) -> None:
    port.close_account(accounts["hdfc"].id)
    with pytest.raises(Problem):
        post_expense(household, accounts["hdfc"], "1.00", "2026-11-01")
    port.reopen_account(accounts["hdfc"].id)
    post_expense(household, accounts["hdfc"], "1.00", "2026-11-01")
    with pytest.raises(NotVisible):
        port.close_account(uuid.uuid4())
    with pytest.raises(NotVisible):
        port.reopen_account(uuid.uuid4())


def test_references_are_normalised_and_found(household: Any, accounts: dict[str, Any]) -> None:
    one = post_expense(household, accounts["hdfc"], "5.00", "2026-11-01")
    two = post_expense(household, accounts["hdfc"], "6.00", "2026-11-02")
    ref = port.add_reference(one.id, "utr", " n-3340 1234/56 ", "owner", "u1")
    assert ref.value == "N3340123456"
    assert (
        port.add_reference(one.id, "utr", "N3340123456", "owner", "u1").id == ref.id
    )  # no duplicate
    port.add_reference(two.id, "upi_rrn", "n3340123456", "extracted", "system")
    assert set(port.entries_with_reference("N3340123456")) == {one.id, two.id}
    assert port.references_for([one.id, two.id])[one.id] == [("utr", "N3340123456")]
    with pytest.raises(Problem, match="Unknown"):
        port.add_reference(one.id, "nope", "x", "owner", "u")
    with pytest.raises(Problem, match="letters or digits"):
        port.add_reference(one.id, "utr", "--- ", "owner", "u")
    with pytest.raises(NotVisible):
        port.add_reference(uuid.uuid4(), "utr", "A1", "owner", "u")
    with pytest.raises(DatabaseError), transaction.atomic():
        EntryReference.objects.filter(id=ref.id).update(value="X")  # append-only


def test_f02_system_accounts_and_v2_categories_exist(household: Any) -> None:
    assert LedgerAccount.objects.get(code="SYS-TDS").type == "asset"
    assert LedgerAccount.objects.get(code="SYS-FX-RESULT").type == "equity"
    for name, kind in (
        ("Deposit interest", "income"),
        ("Unrecorded income", "income"),
        ("Transfer fees", "expense"),
        ("Premature closure penalty", "expense"),
        ("Currency exchange charges", "expense"),
        ("Unrecorded spending", "expense"),
    ):
        assert Category.objects.get(name=name).kind == kind
    assert Category.objects.get(name="Deposit interest").parent.name == "Interest"
    assert Category.objects.get(name="Transfer fees").parent.name == "Bank charges and fees"


def test_seeding_again_is_add_only_and_keeps_a_renamed_category(household: Any) -> None:
    from pfm.ledger.application.categories import seed_categories

    interest = Category.objects.get(name="Interest")
    interest.name = "Bank interest"
    interest.save()
    before = Category.objects.count()
    seed_categories(household["tenant"].id)
    assert Category.objects.count() == before  # nothing duplicated
    assert Category.objects.filter(name="Interest").count() == 0
    assert Category.objects.get(name="Deposit interest").parent_id == interest.id


def test_a_counterpart_link_can_be_undone_and_made_again(
    household: Any, accounts: dict[str, Any]
) -> None:
    audit = AuditActor("user", str(household["owner"].pk), "api", "")
    owner = actor_for(household["owner"].pk)
    ctx = PostingContext(actor=audit)
    savings = LedgerAccount.objects.create(code="SBI", name="SBI", type="asset")
    sent = transactions.record(
        transactions.TransactionRequest(
            kind="transfer",
            date=dt.date(2026, 11, 3),
            description="s",
            amount=Money("5.00"),
            from_account_id=accounts["hdfc"].id,
        ),
        owner,
        ctx,
    )
    got = transactions.record(
        transactions.TransactionRequest(
            kind="transfer",
            date=dt.date(2026, 11, 3),
            description="r",
            amount=Money("5.00"),
            to_account_id=savings.id,
        ),
        owner,
        ctx,
    )
    first = links.link_counterpart(sent, got, owner, audit)
    assert links.is_linked(sent.id) and not links.awaiting_counterpart(sent)
    EntryLink.objects.create(
        from_entry=first.from_entry,
        to_entry=first.to_entry,
        link_type="transfer_counterpart",
        unlinks_link=first,
        created_by="u",
    )
    assert not links.is_linked(sent.id) and links.awaiting_counterpart(sent)
    second = links.link_counterpart(sent, got, owner, audit)  # the same pair again
    assert second.id != first.id and links.is_linked(got.id)

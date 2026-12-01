"""Direct tests for guard clauses the API layer normally rejects first, so each stays proven."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from pfm.audit.application.services import AuditActor
from pfm.common.money import Money
from pfm.common.problems import NotVisible, Problem
from pfm.documents.infrastructure.storage import MemoryObjectStore, get_store, set_store
from pfm.identity.application.membership import actor_for
from pfm.ledger.application import (
    evidence,
    journal,
    links,
    opening,
    periods,
    recurring,
    transactions,
)
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.domain.templates import AccountRef, SplitPartSpec, get_template
from pfm.ledger.infrastructure.management.commands.seed_volume import seed
from pfm.ledger.infrastructure.models import ExpectedEntry, JournalEntry, RecurringItem

pytestmark = pytest.mark.django_db
A = lambda t: AccountRef(uuid.uuid4(), "INR", t)  # noqa: E731
M = Money("10.00")


def audit(household: Any) -> AuditActor:
    return AuditActor("user", str(household["owner"].pk), "api", "")


# ------------------------------------------------------------------ templates
def test_template_guards() -> None:
    transfer, card, loan = (
        get_template("transfer"),
        get_template("card_payment"),
        get_template("loan_payment"),
    )
    with pytest.raises(ValueError, match="asset or liability"):
        transfer(
            amount=M, from_account=A("expense"), to_account=A("asset"), in_transit=A("liability")
        )
    same = A("asset")
    with pytest.raises(ValueError, match="two different"):
        transfer(amount=M, from_account=same, to_account=same, in_transit=A("liability"))
    with pytest.raises(ValueError, match="at least one"):
        transfer(amount=M, from_account=None, to_account=None, in_transit=A("liability"))
    with pytest.raises(ValueError, match="asset account"):
        card(amount=M, from_account=A("liability"), card=A("liability"))
    with pytest.raises(ValueError, match="loan"):
        loan(
            principal=M,
            interest=None,
            from_account=A("asset"),
            loan=A("asset"),
            interest_account=A("expense"),
        )
    with pytest.raises(ValueError, match="asset account"):
        loan(
            principal=M,
            interest=None,
            from_account=A("liability"),
            loan=A("liability"),
            interest_account=A("expense"),
        )
    with pytest.raises(ValueError, match="expense"):
        loan(
            principal=M,
            interest=Money("1.00"),
            from_account=A("asset"),
            loan=A("liability"),
            interest_account=A("asset"),
        )
    lines = loan(
        principal=M,
        interest=Money("0.00"),
        from_account=A("asset"),
        loan=A("liability"),
        interest_account=A("expense"),
    )
    assert len(lines) == 2  # a zero interest adds no line
    with pytest.raises(ValueError, match="asset or liability"):
        get_template("opening_balance")(amount=M, account=A("income"), equity=A("equity"))


def test_split_template_guards() -> None:
    split = get_template("split")
    parts = (SplitPartSpec(M), SplitPartSpec(M))
    with pytest.raises(ValueError, match="asset or liability"):
        split(
            total=Money("20.00"),
            money_account=A("expense"),
            parts=parts,
            category_account=A("expense"),
            receivable_account=None,
        )
    with pytest.raises(ValueError, match="expense account"):
        split(
            total=Money("20.00"),
            money_account=A("asset"),
            parts=parts,
            category_account=A("income"),
            receivable_account=None,
        )
    owed = (SplitPartSpec(M, owed_by_person_id=uuid.uuid4()), SplitPartSpec(M))
    with pytest.raises(ValueError, match="owed back"):
        split(
            total=Money("20.00"),
            money_account=A("asset"),
            parts=owed,
            category_account=A("expense"),
            receivable_account=None,
        )


# ------------------------------------------------------------------ services
def test_evidence_status_guards(household: Any, accounts: dict[str, Any]) -> None:
    owner = actor_for(household["owner"].pk)
    ctx = PostingContext(actor=audit(household))
    req = transactions.TransactionRequest(
        kind="expense",
        date=dt.date(2026, 11, 3),
        description="x",
        amount=M,
        from_account_id=accounts["hdfc"].id,
        post=False,
    )
    draft = transactions.record(req, owner, ctx)
    with pytest.raises(evidence.BadStatus, match="Post the draft"):
        evidence.set_status(draft, "Verified", "r", None, audit(household))
    posted = transactions.record(
        transactions.TransactionRequest(**{**req.__dict__, "post": True}), owner, ctx
    )
    with pytest.raises(evidence.BadStatus, match="not a status"):
        evidence.set_status(posted, "Mystery", "r", None, audit(household))
    with pytest.raises(evidence.BadStatus, match="Say why"):
        evidence.set_status(posted, "Verified", "  ", None, audit(household))


def test_journal_unknown_kind_and_opening_zero(household: Any, accounts: dict[str, Any]) -> None:
    owner = actor_for(household["owner"].pk)
    ctx = PostingContext(actor=audit(household))
    with pytest.raises(Problem, match="journal, an adjustment"):
        journal.build_draft(journal.JournalRequest(dt.date(2026, 11, 1), "x", kind="income"), owner)
    with pytest.raises(Problem, match="above zero"):
        opening.set_opening_balance(
            accounts["hdfc"].id, dt.date(2026, 11, 1), Money("0.00"), owner, ctx
        )


def test_a_member_cannot_link_directly(
    household: Any, accounts: dict[str, Any], member: Any
) -> None:
    _, membership = member
    entry = JournalEntry.objects.model(id=uuid.uuid4())
    with pytest.raises(NotVisible):
        links.link_counterpart(entry, entry, actor_for(membership.user_id), audit(household))


def test_unlock_needs_a_reason_directly(household: Any) -> None:
    owner = actor_for(household["owner"].pk)
    with pytest.raises(Problem, match="why you are unlocking"):
        periods.unlock("2026-10", "  ", owner, audit(household))


def base_request(accounts: dict[str, Any], **extra: Any) -> recurring.RecurringRequest:
    fields: dict[str, Any] = {
        "name": "Rent",
        "kind": "expense",
        "currency": "INR",
        "frequency": "monthly",
        "start_date": dt.date(2026, 11, 5),
        "amount": Money("100.00"),
        "from_account_id": accounts["hdfc"].id,
    }
    fields.update(extra)
    return recurring.RecurringRequest(**fields)


def test_recurring_guards(household: Any, accounts: dict[str, Any]) -> None:
    owner = actor_for(household["owner"].pk)
    a = audit(household)
    with pytest.raises(NotVisible):
        recurring.create(base_request(accounts, from_account_id=uuid.uuid4()), owner, a)
    with pytest.raises(NotVisible):
        recurring.create(base_request(accounts, to_account_id=uuid.uuid4()), owner, a)
    with pytest.raises(NotVisible):
        recurring.create(
            base_request(
                accounts,
                kind="income",
                from_account_id=uuid.uuid4(),
                to_account_id=accounts["hdfc"].id,
            ),
            owner,
            a,
        )
    with pytest.raises(Problem, match="above zero"):
        recurring.create(base_request(accounts, amount=Money("0.00")), owner, a)
    from pfm.ledger.infrastructure.models import Category

    salary = Category.objects.get(name="Salary")
    with pytest.raises(Problem, match="category doesn't fit"):
        recurring.create(base_request(accounts, category_id=salary.id), owner, a)
    transfer = base_request(
        accounts, kind="transfer", to_account_id=accounts["icici"].id, category_id=salary.id
    )
    with pytest.raises(Problem, match="category doesn't fit"):
        recurring.create(transfer, owner, a)


def test_materialise_ignores_ended_items_and_reports_a_broken_schedule(
    household: Any, accounts: dict[str, Any]
) -> None:
    owner = actor_for(household["owner"].pk)
    item = recurring.create(base_request(accounts), owner, audit(household))
    RecurringItem.objects.filter(id=item.id).update(frequency="every_n_days", interval_n=None)
    item.refresh_from_db()
    with pytest.raises(recurring.BadSchedule):
        recurring.materialise(item)
    recurring.end(item, owner, audit(household))
    item.refresh_from_db()
    assert recurring.materialise(item) == 0
    fulfilled = recurring.list_expected(owner, state="fulfilled")
    assert fulfilled == [] and ExpectedEntry.objects.exists()


# ------------------------------------------------------------------ storage and seeding
def test_the_store_is_built_from_settings_and_can_be_replaced() -> None:
    set_store(None)
    with override_settings(STORAGE_BACKEND="memory"):
        assert isinstance(get_store(), MemoryObjectStore)
    set_store(None)


def test_seed_volume_creates_posted_entries_and_validates_the_household(household: Any) -> None:
    assert seed(30) == 30
    assert JournalEntry.objects.filter(state="posted").count() == 30
    call_command("seed_volume", tenant=str(household["tenant"].id), entries=10, years=1)
    assert JournalEntry.objects.filter(state="posted").count() == 40
    with pytest.raises(CommandError):
        call_command("seed_volume", tenant="not-an-id")


def test_a_recurring_item_may_carry_a_matching_category(
    household: Any, accounts: dict[str, Any]
) -> None:
    from pfm.ledger.infrastructure.models import Category

    owner = actor_for(household["owner"].pk)
    rent = Category.objects.get(name="Rent")
    item = recurring.create(base_request(accounts, category_id=rent.id), owner, audit(household))
    assert item.category_id == rent.id

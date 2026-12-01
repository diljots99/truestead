"""T010: `EntriesPosted` is published on post and on reversal, inside the transaction."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from pfm.audit.application.services import AuditActor
from pfm.common import events
from pfm.common.money import Money
from pfm.identity.application.membership import actor_for
from pfm.ledger.application import corrections, transactions
from pfm.ledger.application.events import EntriesPosted
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.infrastructure.models import JournalEntry

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _clean_handlers() -> Any:
    """Start with no handlers, and put the real ones (registered by app configs) back afterwards."""
    saved = list(events._handlers[EntriesPosted])
    events.clear(EntriesPosted)
    yield
    events.clear(EntriesPosted)
    for handler in saved:
        events.register(EntriesPosted, handler)


def record(household: Any, accounts: dict[str, Any], *, post: bool = True) -> JournalEntry:
    audit = AuditActor("user", str(household["owner"].pk), "api", "")
    return transactions.record(
        transactions.TransactionRequest(
            kind="expense",
            date=dt.date(2026, 11, 3),
            description="x",
            amount=Money("100.00"),
            from_account_id=accounts["hdfc"].id,
            post=post,
        ),
        actor_for(household["owner"].pk),
        PostingContext(actor=audit),
    )


def test_a_post_publishes_the_accounts_and_dates_it_touched(
    household: Any, accounts: dict[str, Any]
) -> None:
    got: list[EntriesPosted] = []
    events.register(EntriesPosted, got.append)
    entry = record(household, accounts)
    assert len(got) == 1
    event = got[0]
    assert event.entry_id == entry.id and event.tenant_id == household["tenant"].id
    assert event.kind == "expense" and event.entry_date == dt.date(2026, 11, 3)
    touched = {account for account, _ in event.lines}
    assert touched == {accounts["hdfc"].id, accounts["expenses"].id}
    assert {day for _, day in event.lines} == {dt.date(2026, 11, 3)}


def test_a_reversal_is_published_too(household: Any, accounts: dict[str, Any]) -> None:
    entry = record(household, accounts)
    got: list[EntriesPosted] = []
    events.register(EntriesPosted, got.append)
    audit = AuditActor("user", str(household["owner"].pk), "api", "")
    corrections.correct(
        entry, "mistake", None, actor_for(household["owner"].pk), PostingContext(actor=audit)
    )
    assert [e.kind for e in got] == ["reversal"]


def test_nothing_is_published_for_a_draft(household: Any, accounts: dict[str, Any]) -> None:
    got: list[EntriesPosted] = []
    events.register(EntriesPosted, got.append)
    record(household, accounts, post=False)
    assert got == []


def test_a_failing_handler_rolls_back_the_posting(household: Any, accounts: dict[str, Any]) -> None:
    def refuse(event: EntriesPosted) -> None:
        raise RuntimeError("could not flag the statement")

    events.register(EntriesPosted, refuse)
    with pytest.raises(RuntimeError):
        record(household, accounts)
    assert JournalEntry.objects.filter(state="posted").count() == 0

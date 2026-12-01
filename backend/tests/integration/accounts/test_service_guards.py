"""Service-level guards the API never reaches: owner checks, state refusals and database races.

The API validates input and checks ownership before a service runs, so these call the services
directly. Each guard is a rule the services keep even when called from somewhere else.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import pytest
from django.db import DatabaseError
from rest_framework.test import APIClient

from pfm.accounts.application import (
    candidates,
    clearing,
    linking,
    outside_transfers,
    reconcile,
    statements,
    transfers,
)
from pfm.accounts.application import settings as account_settings
from pfm.accounts.application.errors import OwnerOnly
from pfm.accounts.infrastructure.models import (
    ClearedMark,
    FinancialAccount,
    Statement,
    TransferMatch,
)
from pfm.audit.application.services import AuditActor
from pfm.common.money import Money
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor, actor_for
from pfm.ledger.application import accounts_port
from pfm.ledger.application.posting import PostingContext
from tests.integration.accounts.conftest import inr, post
from tests.integration.accounts.test_us2_reconcile import lines, spend
from tests.integration.accounts.test_us3_transfers import (
    received,
    sent,
    tx,
)

pytestmark = pytest.mark.django_db
AUDIT = AuditActor("user", "tester", "api", "")


@pytest.fixture
def owner(household: Any) -> Actor:
    return actor_for(household["owner"].pk)


@pytest.fixture
def other(member: tuple[APIClient, Any]) -> Actor:
    return actor_for(member[1].user_id)


@pytest.fixture
def october(register: Any, owner_client: APIClient) -> dict[str, Any]:
    account = register(opening_balance=inr("20000.00")).json()
    spend(owner_client, account["ledger_account_id"], "100.00", "2026-10-12")
    row = FinancialAccount.objects.get(id=account["id"])
    created = statements.create(
        _owner_actor(),
        AUDIT,
        statements.StatementInput(
            account_id=row.id,
            period_start=dt.date(2026, 10, 1),
            period_end=dt.date(2026, 10, 31),
            opening_balance=Money("20000.00"),
            closing_balance=Money("19900.00"),
        ),
    )
    return {"account": row, "statement": created, "ledger": account["ledger_account_id"]}


def _owner_actor() -> Actor:
    from pfm.identity.application.membership import owner_actor

    actor = owner_actor()
    assert actor is not None
    return actor


# ------------------------------------------------------------------ US2: marks and reconciling


def test_only_the_owner_marks_and_the_batch_size_is_limited(
    october: dict[str, Any], owner: Actor, other: Actor, owner_client: APIClient
) -> None:
    s, a = october["statement"], october["account"]
    line = lines(owner_client, str(s.id))[-1]["journal_line_id"]
    item = clearing.MarkItem(uuid.UUID(line), "cleared")
    with pytest.raises(OwnerOnly):
        clearing.apply(other, AUDIT, s, a, [item])
    with pytest.raises(Problem):
        clearing.apply(owner, AUDIT, s, a, [])
    with pytest.raises(Problem):
        clearing.apply(owner, AUDIT, s, a, [item] * 501)


def test_marks_follow_the_statement_state_and_changes_are_recorded_once(
    october: dict[str, Any], owner: Actor, owner_client: APIClient, household: Any
) -> None:
    s, a = october["statement"], october["account"]
    line = uuid.UUID(
        next(ln for ln in lines(owner_client, str(s.id)) if ln["in_period"])["journal_line_id"]
    )
    assert clearing.apply(owner, AUDIT, s, a, [clearing.MarkItem(line, "none")]) == 0
    assert clearing.apply(owner, AUDIT, s, a, [clearing.MarkItem(line, "cleared")]) == 1
    assert clearing.apply(owner, AUDIT, s, a, [clearing.MarkItem(line, "cleared")]) == 0
    assert clearing.apply(owner, AUDIT, s, a, [clearing.MarkItem(line, "explained", "pair")]) == 1
    assert ClearedMark.objects.get(statement=s).kind == "explained"
    clearing.apply(owner, AUDIT, s, a, [clearing.MarkItem(line, "cleared")])
    reconcile.reconcile(owner, AUDIT, PostingContext(actor=AUDIT), s, a)
    s.refresh_from_db()
    for mark in ("none", "explained"):
        with pytest.raises(statements.StatementReconciled):
            clearing.apply(owner, AUDIT, s, a, [clearing.MarkItem(line, mark, "x")])
    spend(
        owner_client, october["ledger"], "1.00", "2026-10-14"
    )  # posted later: breaks the statement
    newest = accounts_port.lines_in_range(a.ledger_account_id, dt.date(2026, 10, 14), None)[-1]
    s.state = "reconciled"
    with pytest.raises(statements.StatementReconciled):
        clearing.apply(owner, AUDIT, s, a, [clearing.MarkItem(newest.line_id, "cleared")])


def test_a_replaced_statement_keeps_its_marks_and_the_database_race_is_named(
    october: dict[str, Any], owner: Actor, owner_client: APIClient, monkeypatch: Any
) -> None:
    s, a = october["statement"], october["account"]
    line = uuid.UUID(
        next(ln for ln in lines(owner_client, str(s.id)) if ln["in_period"])["journal_line_id"]
    )

    def lost_race(**kwargs: Any) -> None:
        raise DatabaseError("line_already_cleared: taken")

    monkeypatch.setattr(ClearedMark.objects, "create", lost_race)
    with pytest.raises(clearing.LineAlreadyCleared):
        clearing.apply(owner, AUDIT, s, a, [clearing.MarkItem(line, "cleared")])

    def other_failure(**kwargs: Any) -> None:
        raise DatabaseError("disk full")

    monkeypatch.setattr(ClearedMark.objects, "create", other_failure)
    with pytest.raises(DatabaseError):
        clearing.apply(owner, AUDIT, s, a, [clearing.MarkItem(line, "cleared")])
    monkeypatch.undo()
    s.state = "superseded"
    with pytest.raises(statements.StatementReconciled):
        clearing.apply(owner, AUDIT, s, a, [clearing.MarkItem(line, "cleared")])


def test_reconcile_unreconcile_and_missing_entries_check_who_and_when(
    october: dict[str, Any], owner: Actor, other: Actor, owner_client: APIClient
) -> None:
    s, a = october["statement"], october["account"]
    ctx = PostingContext(actor=AUDIT)
    with pytest.raises(OwnerOnly):
        reconcile.reconcile(other, AUDIT, ctx, s, a)
    with pytest.raises(OwnerOnly):
        reconcile.unreconcile(other, AUDIT, s, "a reason")
    with pytest.raises(Problem):
        reconcile.unreconcile(owner, AUDIT, s, "no")
    entry = reconcile.MissingEntry("expense", dt.date(2026, 10, 20), "Fee", Money("5.00"))
    with pytest.raises(OwnerOnly):
        reconcile.post_missing_entry(other, AUDIT, s, a, entry)
    with pytest.raises(Problem):
        reconcile.post_missing_entry(
            owner,
            AUDIT,
            s,
            a,
            reconcile.MissingEntry("transfer", dt.date(2026, 10, 20), "x", Money("5")),
        )
    s.state = "superseded"
    with pytest.raises(statements.StatementReconciled):
        reconcile.post_missing_entry(owner, AUDIT, s, a, entry)
    s.state = "reconciled"
    with pytest.raises(statements.StatementReconciled):
        reconcile.post_missing_entry(owner, AUDIT, s, a, entry)


def test_a_statement_sets_the_opening_balance_only_once_and_never_negative(
    register: Any, owner: Actor
) -> None:
    unknown = register(nickname="Unknown", opening_balance=None).json()
    known = register(nickname="Known", institution_code="SBI", last4="1111").json()
    first_row = FinancialAccount.objects.get(id=unknown["id"])
    known_row = FinancialAccount.objects.get(id=known["id"])
    ctx = PostingContext(actor=AUDIT)

    def make(account: FinancialAccount, start: dt.date, opening: str) -> Statement:
        return statements.create(
            owner,
            AUDIT,
            statements.StatementInput(
                account_id=account.id,
                period_start=start,
                period_end=start + dt.timedelta(days=29),
                opening_balance=Money(opening),
                closing_balance=Money(opening),
            ),
        )

    with pytest.raises(Conflict):  # the opening balance is already known
        reconcile.reconcile(
            owner,
            AUDIT,
            ctx,
            make(known_row, dt.date(2026, 9, 1), "0"),
            known_row,
            post_opening_balance=True,
        )
    first = make(first_row, dt.date(2026, 9, 1), "0")
    later = make(first_row, dt.date(2026, 10, 1), "0")
    with pytest.raises(Conflict):  # not the first statement
        reconcile.reconcile(owner, AUDIT, ctx, later, first_row, post_opening_balance=True)
    first.opening_balance = Money("-1").amount
    with pytest.raises(Problem):
        reconcile.reconcile(owner, AUDIT, ctx, first, first_row, post_opening_balance=True)
    first.opening_balance = Money("0").amount
    reconcile.reconcile(owner, AUDIT, ctx, first, first_row, post_opening_balance=True)
    first_row.refresh_from_db()
    assert first_row.opening_balance_known is True
    third_row = FinancialAccount.objects.get(
        id=register(
            nickname="Third", institution_code="ICICI", last4="3333", opening_balance=None
        ).json()["id"]
    )
    st = make(third_row, dt.date(2026, 9, 1), "0")
    reconcile.reconcile(
        owner, AUDIT, ctx, st, third_row
    )  # no opening posting, balance becomes known
    third_row.refresh_from_db()
    assert third_row.opening_balance_known is True


def test_statements_check_who_can_see_them_and_report_a_lost_race(
    october: dict[str, Any], owner: Actor, other: Actor, monkeypatch: Any
) -> None:
    s = october["statement"]
    with pytest.raises(NotVisible):
        statements.get_statement(owner, uuid.uuid4())
    with pytest.raises(OwnerOnly):
        statements.attach_document(other, AUDIT, s, b"%PDF-1.7 x", "a.pdf")
    assert statements._previous(october["account"].id, dt.date(2026, 12, 1), s.id) is None
    data = statements.StatementInput(
        account_id=october["account"].id,
        period_start=dt.date(2026, 7, 1),
        period_end=dt.date(2026, 7, 31),
        opening_balance=Money("1"),
        closing_balance=Money("1"),
    )

    def raced(**kwargs: Any) -> None:
        raise DatabaseError("statement_overlap: x")

    monkeypatch.setattr(Statement.objects, "create", raced)
    with pytest.raises(statements.StatementOverlap):
        statements.create(owner, AUDIT, data)

    def broken(**kwargs: Any) -> None:
        raise DatabaseError("something else")

    monkeypatch.setattr(Statement.objects, "create", broken)
    with pytest.raises(DatabaseError):
        statements.create(owner, AUDIT, data)


# ------------------------------------------------------------------ US3: owner checks and races


def loaded(pair: dict[str, Any]) -> tuple[candidates.Loaded, candidates.Loaded]:
    outflows, inflows = candidates.load()
    return outflows[0], inflows[0]


def test_linking_services_are_for_the_owner_and_refuse_bad_pairs(
    owner_client: APIClient, pair: dict[str, Any], owner: Actor, other: Actor
) -> None:
    sent(owner_client, pair)
    received(owner_client, pair)
    out, inn = loaded(pair)
    for call in (
        lambda: linking.link(other, AUDIT, out, inn, method="manual"),
        lambda: linking.confirm(other, AUDIT, uuid.uuid4()),
        lambda: linking.bulk_confirm(other, AUDIT, [uuid.uuid4()]),
        lambda: linking.manual_link(other, AUDIT, out.candidate.entry_id, inn.candidate.entry_id),
        lambda: transfers.dismiss(other, AUDIT, uuid.uuid4()),
        lambda: outside_transfers.classify(
            other, AUDIT, uuid.uuid4(), outside_transfers.Classification("expense")
        ),
    ):
        with pytest.raises(OwnerOnly):
            call()
    with pytest.raises(Problem):
        linking.bulk_confirm(owner, AUDIT, [])
    with pytest.raises(linking.DirectionMismatch):
        linking.link(owner, AUDIT, inn, out, method="manual")
    with pytest.raises(NotVisible):
        linking.get_match(uuid.uuid4())
    with pytest.raises(NotVisible):
        linking.get_proposal(uuid.uuid4())
    with pytest.raises(Problem):
        outside_transfers.classify(
            owner, AUDIT, uuid.uuid4(), outside_transfers.Classification("bogus")
        )
    match = linking.link(owner, AUDIT, out, inn, method="manual")
    with pytest.raises(linking.AlreadyLinked):  # the same Loaded pair again, now stale
        linking.link(owner, AUDIT, out, inn, method="manual")
    for who, call in (
        (other, lambda w: linking.review(w, AUDIT, match)),
        (other, lambda w: linking.unlink(w, AUDIT, match, "because")),
    ):
        with pytest.raises(OwnerOnly):
            call(who)
    with pytest.raises(Problem):
        linking.unlink(owner, AUDIT, match, "x")
    linking.unlink(owner, AUDIT, match, "undo")
    with pytest.raises(Conflict):
        linking.review(owner, AUDIT, TransferMatch.objects.get(id=match.id))


def test_one_account_cannot_be_both_sides_of_a_transfer(
    owner_client: APIClient, pair: dict[str, Any], owner: Actor
) -> None:
    sent(owner_client, pair, amount="100.00")
    again = tx(owner_client, "income", "2026-11-05", "100.00", to_account_id=pair["out"])
    out = candidates.load()[0][0]
    same = next(i for i in candidates.load()[1] if i.candidate.entry_id == uuid.UUID(again["id"]))
    with pytest.raises(linking.SameAccount):
        linking.link(owner, AUDIT, out, same, method="manual")


def test_a_proposal_goes_stale_when_one_of_its_entries_is_corrected(
    owner_client: APIClient, pair: dict[str, Any], owner: Actor
) -> None:
    out_entry = sent(owner_client, pair)
    received(owner_client, pair)
    transfers.run_matching()
    [proposal] = transfers.list_proposals(owner, "open")
    reversed_ = post(owner_client, f"/entries/{out_entry['id']}/corrections", {"reason": "mistake"})
    assert reversed_.status_code == 201, reversed_.json()
    with pytest.raises(linking.ProposalClosed):
        linking.confirm(owner, AUDIT, uuid.UUID(proposal["id"]))
    assert transfers.list_proposals(owner, "stale")[0]["id"] == proposal["id"]
    # run again: nothing open remains, and a proposal that lost a line is marked stale
    other_in = received(owner_client, pair, date="2026-11-07")
    del other_in
    assert transfers.run_matching().proposed == 0


def test_a_run_marks_open_proposals_stale_when_a_line_leaves(
    owner_client: APIClient, pair: dict[str, Any], owner: Actor
) -> None:
    out_entry = sent(owner_client, pair)
    received(owner_client, pair)
    transfers.run_matching()
    post(owner_client, f"/entries/{out_entry['id']}/corrections", {"reason": "mistake"})
    assert transfers.run_matching().stale == 1
    assert transfers.list_proposals(owner, "open") == []


def test_when_an_automatic_link_is_refused_the_pair_is_proposed_instead(
    owner_client: APIClient, pair: dict[str, Any], owner: Actor, monkeypatch: Any
) -> None:
    sent(owner_client, pair, description="UPI/412345678901/a")
    received(owner_client, pair, description="UPI/412345678901/b")

    def refuse(*args: Any, **kwargs: Any) -> None:
        raise Problem("The month is locked.")

    monkeypatch.setattr(linking, "link", refuse)
    outcome = transfers.run_matching()
    assert (outcome.auto_linked, outcome.proposed) == (0, 1)


def test_settings_check_who_and_what_even_when_called_directly(
    household: Any, owner: Actor, other: Actor
) -> None:
    good: dict[str, Any] = {
        "transfer_window_days": 3,
        "fee_tolerance_amount": Money("500"),
        "fee_tolerance_pct": "1",
        "fx_tolerance_pct": "3",
    }
    with pytest.raises(OwnerOnly):
        account_settings.update(other, AUDIT, **good)
    with pytest.raises(Problem):
        account_settings.update(owner, AUDIT, **{**good, "transfer_window_days": 11})
    for bad in ("abc", "NaN", "-1", "101"):
        with pytest.raises(Problem):
            account_settings.update(owner, AUDIT, **{**good, "fee_tolerance_pct": bad})
    with pytest.raises(Problem):
        account_settings.update(owner, AUDIT, **{**good, "fee_tolerance_amount": Money("5", "USD")})


def test_an_account_with_no_institution_or_last_four_is_still_matched_and_references_are_kept(
    owner_client: APIClient, pair: dict[str, Any], register: Any
) -> None:
    plain = register(
        type="cash_wallet",
        institution_code=None,
        nickname="Plain",
        last4=None,
        opening_balance=inr("0.00"),
    ).json()
    sent(owner_client, pair, amount="300.00", description="UPI/412345678901/cash")
    tx(
        owner_client,
        "income",
        "2026-11-05",
        "300.00",
        to_account_id=plain["ledger_account_id"],
        description="UPI/412345678901/cash in",
    )
    tx(
        owner_client,
        "income",
        "2026-11-05",
        "300.00",
        to_account_id=pair["in"],
        description="UPI/412345678901/other",
    )
    transfers.run_matching()
    transfers.run_matching()  # references are already stored the second time
    assert len(transfers.list_proposals(_owner_actor(), "open")) == 2


def test_a_fee_without_a_category_posts_uncategorised_when_the_default_is_off(
    owner_client: APIClient, pair: dict[str, Any], owner: Actor
) -> None:
    from pfm.ledger.infrastructure.models import Category

    Category.objects.filter(name="Transfer fees").update(active=False)
    sent(owner_client, pair, amount="1000.00")
    received(owner_client, pair, amount="995.00")
    transfers.run_matching()
    [proposal] = transfers.list_proposals(owner, "open")
    match = linking.confirm(owner, AUDIT, uuid.UUID(proposal["id"]))
    assert match.fee_entry_id is not None


def test_entries_with_two_tracked_sides_or_more_than_two_lines_are_not_candidates(
    owner_client: APIClient, pair: dict[str, Any], folks: dict[str, Any]
) -> None:
    tx(
        owner_client,
        "transfer",
        "2026-11-05",
        "300.00",
        from_account_id=pair["out"],
        to_account_id=pair["in"],
    )
    tx(
        owner_client,
        "split",
        "2026-11-05",
        "300.00",
        from_account_id=pair["out"],
        parts=[{"amount": inr("100.00")}, {"amount": inr("200.00")}],
    )
    assert candidates.load() == ([], [])


def test_references_missing_from_an_old_entry_are_read_from_its_narration(
    owner_client: APIClient, pair: dict[str, Any], monkeypatch: Any
) -> None:
    from pfm.accounts.application import transfer_events
    from pfm.common import events
    from pfm.ledger.application.events import EntriesPosted
    from pfm.ledger.infrastructure.models import EntryReference

    saved = list(events._handlers[EntriesPosted])
    events._handlers[EntriesPosted] = [
        h for h in saved if h is not transfer_events.on_entries_posted
    ]
    try:  # as if posted before references were read at posting time
        entry = sent(owner_client, pair, description="UPI/412345678901/old")
        received(owner_client, pair, description="UPI/412345678901/old")
    finally:
        events._handlers[EntriesPosted] = saved
    assert not EntryReference.objects.filter(entry_id=entry["id"]).exists()
    candidates.load()
    assert EntryReference.objects.filter(entry_id=entry["id"], kind="upi_rrn").exists()

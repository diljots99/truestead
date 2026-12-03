"""The ledger and accounts functions added for reporting (T013, T014, T015), on real postings."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal as D
from typing import Any

import pytest

from pfm.accounts.application import report_port
from pfm.audit.application.services import AuditActor
from pfm.common.money import Money
from pfm.ledger.application import categories, periods
from pfm.ledger.application import report_queries as rq
from pfm.ledger.application.posting import PostingContext, post
from pfm.ledger.domain.entries import EntryDraft, Line, Side
from pfm.ledger.infrastructure.models import (
    Category,
    CategoryVersion,
    JournalLine,
    LedgerAccount,
)

pytestmark = pytest.mark.django_db
d = dt.date
UTC = dt.UTC


def at(day: int) -> dt.datetime:
    return dt.datetime(2026, 11, day, 12, tzinfo=UTC)


def journal(ctx: PostingContext, day: int, *legs: tuple[LedgerAccount, Side, str]) -> Any:
    lines = tuple(Line(a.id, side, Money(D(amount)), "INR") for a, side, amount in legs)
    return post(EntryDraft(d(2026, 11, day), f"entry {day}", "journal", lines), ctx)


@pytest.fixture
def audit(actor: Any) -> AuditActor:
    return AuditActor("user", str(actor.user_id), "api", "")


def test_category_history_shows_the_tree_as_it_was(audit: AuditActor, fixed_clock: Any) -> None:
    food = categories.create_category("Zed food", "expense", None, audit)
    untouched = categories.create_category("Zed travel", "expense", None, audit)
    later = fixed_clock._at + dt.timedelta(days=5)
    before_rename = fixed_clock.now()
    fixed_clock._at = later
    categories.update_category(food, {"name": "Zed groceries"}, audit)
    categories.update_category(food, {"name": "Zed groceries and dining"}, audit)  # second change
    assert (
        CategoryVersion.objects.filter(category=food).count() == 3
    )  # created, renamed, renamed again

    def names(cutoff: dt.datetime) -> dict[Any, str]:
        return {c.id: c.name for c in rq.category_tree_as_of(cutoff)}

    assert names(before_rename)[food.id] == "Zed food"
    assert names(later)[food.id] == "Zed groceries and dining"
    assert names(dt.datetime(2000, 1, 1, tzinfo=UTC))[food.id] == "Zed food"  # earliest version
    assert names(later)[untouched.id] == "Zed travel"
    assert CategoryVersion.objects.filter(category=untouched).count() == 1


def test_a_retag_after_the_cutoff_does_not_move_an_earlier_figure(
    actor: Any, ctx: PostingContext, accounts: dict[str, Any], audit: AuditActor, fixed_clock: Any
) -> None:
    food = categories.create_category("Zed food", "expense", None, audit)
    fuel = categories.create_category("Zed fuel", "expense", None, audit)
    entry = journal(
        ctx,
        3,
        (accounts["expenses"], Side.DEBIT, "500.00"),
        (accounts["hdfc"], Side.CREDIT, "500.00"),
    )
    line = JournalLine.objects.get(entry=entry, ledger_account=accounts["expenses"])
    categories.tag_line(line, food, source="owner", actor=audit)
    first_cutoff = fixed_clock.now()
    fixed_clock._at += dt.timedelta(hours=1)
    categories.tag_line(line, fuel, source="owner", actor=audit)
    now = fixed_clock.now()
    old = rq.category_totals_as_of(d(2026, 11, 1), d(2026, 11, 30), first_cutoff)
    new = rq.category_totals_as_of(d(2026, 11, 1), d(2026, 11, 30), now)
    assert old == {food.id: D("500.00")} and new == {fuel.id: D("500.00")}
    # the drill-down for a category shows the line only under the category that held it then
    page, count, total = rq.lines_for_drill_down(
        category_ids=[food.id], start=d(2026, 11, 1), end=d(2026, 11, 30), cutoff=first_cutoff
    )
    assert count == 1 and total == D("500.00") and page[0].id == line.id
    none, zero, nothing = rq.lines_for_drill_down(
        category_ids=[food.id], start=d(2026, 11, 1), end=d(2026, 11, 30), cutoff=now
    )
    assert none == [] and zero == 0 and nothing == D("0")
    # an untagged expense line reports under Uncategorised
    entry2 = journal(
        ctx,
        4,
        (accounts["expenses"], Side.DEBIT, "70.00"),
        (accounts["hdfc"], Side.CREDIT, "70.00"),
    )
    uncategorised = Category.objects.get(kind="expense", is_uncategorised=True)
    _, count2, total2 = rq.lines_for_drill_down(
        category_ids=[uncategorised.id], end=d(2026, 11, 30), cutoff=now
    )
    assert count2 == 1 and total2 == D("70.00")
    ids = [
        ln.entry_id
        for ln in rq.lines_for_drill_down(
            account_ids=[accounts["hdfc"].id], end=d(2026, 11, 30), cutoff=now, limit=1
        )[0]
    ]
    assert ids == [entry2.id]  # newest first, paged


def test_flows_split_across_carriers_without_losing_a_paisa(
    ctx: PostingContext, accounts: dict[str, Any], fixed_clock: Any
) -> None:
    savings = LedgerAccount.objects.create(code="SBI-SAV", name="SBI Savings", type="asset")
    journal(
        ctx,
        6,
        (accounts["expenses"], Side.DEBIT, "100.01"),
        (accounts["hdfc"], Side.CREDIT, "60.00"),
        (savings, Side.CREDIT, "40.01"),
    )
    journal(  # no balance-sheet account on the entry: income against expense
        ctx,
        7,
        (accounts["expenses"], Side.DEBIT, "10.00"),
        (accounts["income"], Side.CREDIT, "10.00"),
    )
    flows = rq.flows_by_leg(d(2026, 11, 1), d(2026, 11, 30), fixed_clock.now())
    paid = [f for f in flows if f.carrier_account_id in (accounts["hdfc"].id, savings.id)]
    assert sum(f.amount for f in paid) == D("100.01") and len(paid) == 2
    lonely = [f for f in flows if f.carrier_account_id is None]
    assert {f.amount for f in lonely} == {D("10.00")}


def test_net_debits_gains_locks_and_first_activity(
    actor: Any, ctx: PostingContext, accounts: dict[str, Any], audit: AuditActor, fixed_clock: Any
) -> None:
    gain = LedgerAccount.objects.get(code=rq.REALISED_GAIN_CODE)
    journal(ctx, 2, (accounts["hdfc"], Side.DEBIT, "900.00"), (gain, Side.CREDIT, "900.00"))
    journal(
        ctx,
        9,
        (accounts["expenses"], Side.DEBIT, "40.00"),
        (gain, Side.CREDIT, "10.00"),
        (accounts["hdfc"], Side.CREDIT, "30.00"),
    )
    assert rq.realised_gains(d(2026, 11, 1), d(2026, 11, 30)) == D("910.00")
    assert rq.net_debits(d(2026, 11, 30))[accounts["hdfc"].id] == D("870.00")
    assert rq.net_debits(d(2026, 11, 30), since=d(2026, 11, 5))[accounts["hdfc"].id] == D("-30.00")
    assert rq.first_activity()[accounts["hdfc"].id] == d(2026, 11, 2)
    assert rq.lock_cutoff([]) is None and rq.lock_cutoff(["2026-10"]) is None
    periods.set_locking(True, actor, audit)
    periods.lock("2026-10", actor, audit)
    assert rq.locked_months() == {"2026-10"}
    assert rq.lock_cutoff(["2026-10"]) == fixed_clock.now()
    assert rq.lock_cutoff(["2026-10", "2026-11"]) is None
    legs = rq.legs_touching(d(2026, 11, 1), d(2026, 11, 30), {accounts["expenses"].id})
    assert {leg.ledger_account_id for leg in legs} >= {accounts["expenses"].id, accounts["hdfc"].id}


def test_account_report_port(household: Any, pair: dict[str, Any], folks: dict[str, Any]) -> None:
    classified = report_port.classify()
    assert len(classified) >= 2
    first = next(iter(classified.values()))
    assert first.report_class and first.currency == "INR"
    financial_id = first.financial_account_id
    shares = report_port.responsibility_shares_as_of(financial_id, d(2026, 11, 30))
    assert sum(s.legal_pct for s in shares) == D("100")
    assert report_port.responsibility_shares_as_of(financial_id, d(1999, 1, 1)) == ()
    assert report_port.share_change_dates(financial_id, d(2000, 1, 1), d(2030, 1, 1)) == []
    assert report_port.person_names()

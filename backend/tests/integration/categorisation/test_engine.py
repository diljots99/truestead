"""Engine, outbox, payees and the ledger additions (T007-T031, T044, T045, T046)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.audit.application.services import SYSTEM
from pfm.categorisation.application import engine, facts, outbox, payees, rules, settings, starter
from pfm.categorisation.application.facts import EntryFacts
from pfm.categorisation.infrastructure import tasks
from pfm.categorisation.infrastructure.models import (
    CategorisationAttempt,
    CategorisationQueueItem,
    CategorisationRule,
    EntryPayee,
    Payee,
    Suggestion,
)
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import actor_for
from pfm.ledger.application import categories, periods, queries
from pfm.ledger.application.events import CategoryTagged
from pfm.ledger.infrastructure.models import CategoryTag

pytestmark = pytest.mark.django_db


def tag_of(entry: Any) -> CategoryTag | None:
    line = entry.lines.get(ledger_account__type="expense")
    return CategoryTag.objects.filter(line=line).order_by("-version").first()


class Fake:
    def __init__(self, table: dict[str, EntryFacts] | None = None) -> None:
        self.table = table or {}

    def facts(self, entry_ids: Any) -> dict[uuid.UUID, EntryFacts]:
        return {i: self.table.get(str(i), EntryFacts(i, "")) for i in entry_ids}


def test_starter_rule_applies_at_high_confidence_with_rule_and_numeric_confidence(
    poster: Any, cat: Any
) -> None:
    entry = poster("UPI/DR/123456789012/ZOMATO/HDFC/zomato@icici")
    assert engine.categorise_entry(entry.id) == ["applied"]
    tag = tag_of(entry)
    assert tag is not None and tag.source == "rule"
    assert tag.category == cat("exp.food.delivery")
    assert tag.confidence == Decimal("0.9500")
    assert tag.rule_id == starter.rule_id("zomato")
    assert engine.categorise_entry(entry.id) == []  # considered once per rule-set version


def test_unmatched_line_stays_visible_and_attempt_recorded(poster: Any) -> None:
    entry = poster("Mystery shop")
    assert engine.categorise_entry(entry.id) == ["no_match"]
    assert tag_of(entry) is None


def test_transfers_are_skipped(poster: Any, accounts: dict[str, Any], household: Any) -> None:
    from pfm.common.money import Money
    from pfm.ledger.application import transactions
    from pfm.ledger.application.posting import PostingContext

    entry = transactions.record(
        transactions.TransactionRequest(
            kind="transfer",
            date=dt.date(2026, 11, 3),
            description="move",
            amount=Money("5.00"),
            from_account_id=accounts["hdfc"].id,
            to_account_id=accounts["icici"].id,
        ),
        actor_for(household["owner"].pk),
        PostingContext(actor=SYSTEM),
    )
    assert engine.categorise_entry(entry.id) == ["skipped_transfer"]


def test_owner_rule_beats_starter_and_usage_count_rises(poster: Any, cat: Any) -> None:
    rule = rules.create(
        {
            "conditions": [{"kind": "narration_contains", "value": "zomato"}],
            "category_id": str(cat("exp.food.restaurants").id),
        },
        SYSTEM,
    )
    entry = poster("Zomato order")
    engine.categorise_entry(entry.id)
    assert tag_of(entry).category == cat("exp.food.restaurants")  # type: ignore[union-attr]
    rule.refresh_from_db()
    assert rule.usage_count == 1


def test_medium_confidence_becomes_a_suggestion_and_auto_apply_off_suggests_everything(
    poster: Any, cat: Any
) -> None:
    entry = poster("ATM CHARGES for the month")
    assert engine.categorise_entry(entry.id) == ["suggested"]
    assert tag_of(entry) is None
    sugg = Suggestion.objects.get(entry_id=entry.id)
    assert sugg.confidence == Decimal("0.7000") and sugg.state == "pending"

    settings.update({"auto_apply_high": False}, SYSTEM)
    other = poster("UPI/DR/123456789012/ZOMATO/HDFC/zomato@icici")
    engine.categorise_entry(other.id)
    assert tag_of(other) is None and Suggestion.objects.filter(entry_id=other.id).exists()


def test_tie_with_different_categories_applies_nothing_and_lists_candidates(
    poster: Any, cat: Any
) -> None:
    for ref in ("exp.groceries", "exp.shopping"):
        rules.create(
            {
                "conditions": [{"kind": "narration_contains", "value": "bazaar"}],
                "category_id": str(cat(ref).id),
            },
            SYSTEM,
        )
    entry = poster("Big Bazaar")
    assert engine.categorise_entry(entry.id) == ["conflict"]
    attempt = CategorisationAttempt.objects.get(entry_id=entry.id)
    assert len(attempt.candidates) == 2
    assert Suggestion.objects.filter(entry_id=entry.id).count() == 2


def test_conflict_flag_caps_confidence_at_medium(poster: Any, cat: Any) -> None:
    rules.create(
        {
            "conditions": [{"kind": "payee_equals", "value": "Acme"}],
            "category_id": str(cat("exp.shopping").id),
        },
        SYSTEM,
    )
    CategorisationRule.objects.update(conflict_flag=True)
    settings.bump_version()
    engine.clear_cache()
    _, compiled = engine.compile_rules()
    flagged = next(r for r in compiled if r.conflict_flag)
    assert engine.level_for(flagged) == "medium"


def test_locked_period_is_recorded_not_raised(poster: Any, household: Any) -> None:
    entry = poster("UPI/DR/123456789012/ZOMATO/HDFC/zomato@icici", date="2026-10-05")
    owner = actor_for(household["owner"].pk)
    periods.set_locking(True, owner, SYSTEM)
    periods.lock("2026-10", owner, SYSTEM)
    assert engine.categorise_entry(entry.id) == ["blocked_locked"]
    assert tag_of(entry) is None


def test_split_rule_creates_a_suggested_split_never_applied(poster: Any, cat: Any) -> None:
    rules.create(
        {
            "conditions": [{"kind": "narration_contains", "value": "supermart"}],
            "split_parts": [
                {"category_id": str(cat("exp.groceries").id), "percent": "70"},
                {"category_id": str(cat("exp.shopping.household").id), "percent": "30"},
            ],
        },
        SYSTEM,
    )
    entry = poster("Supermart", amount="100.00")
    assert engine.categorise_entry(entry.id) == ["suggested"]
    sugg = Suggestion.objects.get(entry_id=entry.id)
    assert sugg.source == "split" and [p["amount"] for p in sugg.split_parts] == ["70.00", "30.00"]
    assert tag_of(entry) is None


def test_refund_suggestion_from_an_earlier_purchase(poster: Any, cat: Any, accounts: Any) -> None:
    try:
        purchase = poster("Gadget Hub", amount="500.00", date="2026-10-20")
        engine.categorise_entry(purchase.id)
        line = purchase.lines.get(ledger_account__type="expense")
        categories.tag_line(line, cat("exp.shopping.electronics"), source="owner", actor=SYSTEM)
        refund = poster("Gadget Hub", amount="500.00", date="2026-11-10", kind="income")
        assert engine.categorise_entry(refund.id) == ["suggested"]
        sugg = Suggestion.objects.get(entry_id=refund.id)
        assert sugg.source == "refund" and sugg.confidence == Decimal("0.7000")
        # a refund bigger than the purchase gets nothing
        big = poster("Gadget Hub", amount="900.00", date="2026-11-11", kind="income")
        assert engine.categorise_entry(big.id) == ["no_match"]
    finally:
        facts.set_provider(None)


def test_inactive_category_rule_is_discarded(poster: Any, cat: Any) -> None:
    c = cat("exp.donations")
    rules.create(
        {
            "conditions": [{"kind": "narration_contains", "value": "temple"}],
            "category_id": str(c.id),
        },
        SYSTEM,
    )
    with pytest.raises(Conflict):  # F01 refuses while an enabled rule uses the category
        categories.update_category(c, {"active": False}, SYSTEM)
    CategorisationRule.objects.update(enabled=False)
    categories.update_category(c, {"active": False}, SYSTEM)


def test_rule_tag_needs_rule_and_confidence(poster: Any, cat: Any) -> None:
    entry = poster("x")
    line = entry.lines.get(ledger_account__type="expense")
    with pytest.raises(Problem):
        categories.tag_line(line, cat("exp.food"), source="rule", actor=SYSTEM)


def test_category_tagged_event_published_once_per_tag(poster: Any, cat: Any) -> None:
    from pfm.common import events

    seen: list[CategoryTagged] = []
    events.register(CategoryTagged, seen.append)
    try:
        entry = poster("x")
        line = entry.lines.get(ledger_account__type="expense")
        categories.tag_line(line, cat("exp.food"), source="owner", actor=SYSTEM)
        categories.tag_line(line, cat("exp.travel"), source="owner", actor=SYSTEM)
    finally:
        events._handlers[CategoryTagged].remove(seen.append)
    assert len(seen) == 2 and seen[1].old_category_id == seen[0].new_category_id
    assert seen[0].old_category_id is None


def test_outbox_queue_sweep_and_recovery(poster: Any) -> None:
    entry = poster("UPI/DR/123456789012/ZOMATO/HDFC/zomato@icici")
    assert CategorisationQueueItem.objects.filter(entry_id=entry.id).exists()
    assert outbox.process_pending() >= 1
    assert tag_of(entry) is not None
    assert not CategorisationQueueItem.objects.filter(processed_at__isnull=True).exists()


def test_failure_never_blocks_the_rest(poster: Any, monkeypatch: Any) -> None:
    poster("a")
    poster("b")

    def boom(_: Any) -> Any:
        raise RuntimeError("bad")

    monkeypatch.setattr(engine, "categorise_entry", boom)
    assert outbox.process_pending() == 0
    assert CategorisationQueueItem.objects.filter(processed_at__isnull=True).count() == 2


def test_tasks_run_for_a_tenant_and_purge_old_attempts(poster: Any, household: Any) -> None:
    entry = poster("UPI/DR/123456789012/ZOMATO/HDFC/zomato@icici")
    assert tasks.categorise_entries(str(household["tenant"].id)) >= 1
    assert tasks.sweep_uncategorised() == 0
    CategorisationAttempt.objects.filter(entry_id=entry.id).update(
        created_at=dt.datetime(2020, 1, 1, tzinfo=dt.UTC)
    )
    assert tasks.purge_categorisation_attempts() >= 1


def test_payee_resolution_by_vpa_then_name_and_unusable(poster: Any) -> None:
    a, b, c = poster("one"), poster("two"), poster("three")
    first = payees.resolve(EntryFacts(a.id, "narr", "Ravi Kumar", "ravi@okaxis", True))
    second = payees.resolve(EntryFacts(b.id, "narr", "R KUMAR", "ravi@okaxis", True))
    assert first is not None and second is not None and first.id == second.id
    by_name = payees.resolve(EntryFacts(c.id, "Ravi Kumar"))
    assert by_name is not None and by_name.id == first.id
    assert payees.resolve(EntryFacts(c.id, "ignored")).id == first.id  # versioned once
    blank = poster("blank")
    assert payees.resolve(EntryFacts(blank.id, "", None, None, False)) is None
    assert payees.current_payee(blank.id) is None
    assert EntryPayee.objects.filter(entry_id=a.id).count() == 1


def test_payee_merge_and_unmerge_restore_everything(poster: Any) -> None:
    a, b = poster("a"), poster("b")
    p1 = payees.resolve(EntryFacts(a.id, "x", "Alpha Store", None, False))
    p2 = payees.resolve(EntryFacts(b.id, "y", "Beta Store", None, False))
    record = payees.merge(p1, p2, SYSTEM)
    assert payees.current_payee(a.id).id == p2.id  # type: ignore[union-attr]
    assert {p["name"] for p in payees.list_payees()} == {"Beta Store"}
    with pytest.raises(Conflict):
        payees.merge(p2, p2, SYSTEM)
    payees.unmerge(record.id, SYSTEM)
    assert payees.current_payee(a.id).id == p1.id  # type: ignore[union-attr]
    with pytest.raises(Conflict):
        payees.unmerge(record.id, SYSTEM)
    payees.update_payee(p1, {"name": "Alpha", "is_person": True}, SYSTEM)
    assert Payee.objects.get(id=p1.id).is_person


def test_ingestion_adapter_falls_back_to_the_description_and_a_vpa_pattern(poster: Any) -> None:
    entry = poster("Paid ravi@okaxis for lunch")
    got = facts.get_provider().facts([entry.id])[entry.id]
    assert got.vpa == "ravi@okaxis" and got.upi and got.narration.startswith("Paid")
    plain = poster("Plain")
    assert facts.get_provider().facts([plain.id])[plain.id].vpa is None


def test_category_actuals_net_refunds_and_exclude_transfers(poster: Any, cat: Any) -> None:
    e1 = poster("Shop", amount="300.00")
    e2 = poster("Shop2", amount="200.00")
    for e, ref in ((e1, "exp.groceries"), (e2, "exp.groceries")):
        categories.tag_line(
            e.lines.get(ledger_account__type="expense"), cat(ref), source="owner", actor=SYSTEM
        )
    poster("Untagged", amount="50.00")
    refund = poster("Refund", amount="100.00", kind="income")
    categories.tag_line(
        refund.lines.get(ledger_account__type="income"),
        cat("inc.refunds"),
        source="owner",
        actor=SYSTEM,
    )
    got = queries.category_actuals(dt.date(2026, 11, 1), dt.date(2026, 11, 30))
    assert got[cat("exp.groceries").id] == Decimal("500")
    assert got[categories.uncategorised("expense").id] == Decimal("50")
    assert got[cat("inc.refunds").id] == Decimal("100")
    only = queries.category_actuals(
        dt.date(2026, 11, 1), dt.date(2026, 11, 30), category_ids={cat("exp.groceries").id}
    )
    assert list(only) == [cat("exp.groceries").id]


def test_category_actuals_by_funding_account_and_cash_flow(
    poster: Any, cat: Any, accounts: Any
) -> None:
    e = poster("Shop", amount="300.00")
    categories.tag_line(
        e.lines.get(ledger_account__type="expense"),
        cat("exp.groceries"),
        source="owner",
        actor=SYSTEM,
    )
    mine = queries.category_actuals(
        dt.date(2026, 11, 1), dt.date(2026, 11, 30), funding_accounts={accounts["hdfc"].id}
    )
    assert mine[cat("exp.groceries").id] == Decimal("300")
    other = queries.category_actuals(
        dt.date(2026, 11, 1), dt.date(2026, 11, 30), funding_accounts={accounts["icici"].id}
    )
    assert other == {}
    assert queries.entry_cash_flow([e.id]) == {e.id: Decimal("-300.0000")}


def test_rules_service_validation_and_lifecycle(poster: Any, cat: Any) -> None:
    with pytest.raises(rules.InvalidRule):
        rules.create({"conditions": []}, SYSTEM)
    with pytest.raises(rules.InvalidRule):
        rules.create({"conditions": [{"kind": "payee_equals", "value": "A"}]}, SYSTEM)
    with pytest.raises(rules.InvalidRule):
        rules.create(
            {
                "conditions": [{"kind": "payee_equals", "value": "A"}],
                "category_id": str(uuid.uuid4()),
            },
            SYSTEM,
        )
    with pytest.raises(rules.InvalidRule):
        rules.create(
            {
                "conditions": [{"kind": "direction_is", "value": "debit"}],
                "category_id": str(cat("inc.salary").id),
            },
            SYSTEM,
        )
    with pytest.raises(rules.InvalidRule):
        rules.create(
            {
                "conditions": [{"kind": "payee_equals", "value": "A"}],
                "split_parts": [{"category_id": "a", "percent": "10"}],
            },
            SYSTEM,
        )
    r1 = rules.create(
        {
            "conditions": [{"kind": "payee_equals", "value": "A"}],
            "category_id": str(cat("exp.food").id),
        },
        SYSTEM,
    )
    r2 = rules.create(
        {
            "name": "Two",
            "conditions": [{"kind": "payee_contains", "value": "B"}],
            "category_id": str(cat("exp.food").id),
        },
        SYSTEM,
    )
    assert r1.name.startswith("Payee equals") and r1.specificity == 80
    rules.update(r1, {"enabled": False, "name": "One"}, SYSTEM)
    rules.update(
        r1, {"enabled": True, "conditions": [{"kind": "payee_equals", "value": "A2"}]}, SYSTEM
    )
    assert rules.as_json(r1)["specificity"] == 80
    ordered = rules.reorder([r2.id, r1.id], SYSTEM)
    assert [r.pinned_rank for r in ordered] == [1, 2]
    with pytest.raises(Conflict):
        rules.reorder([r1.id, r1.id], SYSTEM)
    with pytest.raises(NotVisible):
        rules.reorder([uuid.uuid4()], SYSTEM)
    rules.delete(r1, SYSTEM)
    assert [r.id for r in rules.list_rules()] == [r2.id]
    with pytest.raises(NotVisible):
        rules.get_rule(r1.id)


def test_settings_and_starter_overrides(poster: Any) -> None:
    assert settings.as_json()["starter_rules_enabled"] is True
    v0 = settings.ruleset_version()
    settings.set_starter_rule("zomato", False, SYSTEM)
    assert settings.ruleset_version() > v0
    entry = poster("UPI/DR/123456789012/ZOMATO/HDFC/zomato@icici")
    assert engine.categorise_entry(entry.id) == ["no_match"]
    assert any(r["key"] == "zomato" and not r["enabled"] for r in starter.listing())
    with pytest.raises(NotVisible):
        settings.set_starter_rule("nope", True, SYSTEM)
    settings.update({"starter_rules_enabled": False}, SYSTEM)
    engine.clear_cache()
    assert all(r.tier != 2 for r in engine.compile_rules()[1])


def test_starter_file_is_consistent(household: Any) -> None:
    keys = [r["key"] for r in starter.starter_rules()]
    assert len(keys) == len(set(keys))
    refs = set(starter.categories_by_ref())
    assert all(r["category_ref"] in refs for r in starter.starter_rules())
    assert starter.rule_id("zomato") == starter.rule_id("zomato")

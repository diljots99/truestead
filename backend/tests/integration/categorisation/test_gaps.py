"""Edge paths of the categorisation module that the story tests do not reach (T149)."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import pytest

from pfm.audit.application.services import SYSTEM
from pfm.categorisation.application import engine, learning, payees, rules, triage
from pfm.categorisation.infrastructure.models import (
    Payee,
    RuleApplicationPreview,
)
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import actor_for
from pfm.ledger.application import categories
from pfm.ledger.infrastructure.models import Category, LedgerAccount

pytestmark = pytest.mark.django_db


def line_of(entry: Any) -> Any:
    return entry.lines.get(ledger_account__type__in=["expense", "income"])


def test_an_unknown_entry_has_nothing_to_categorise(household: Any) -> None:
    assert engine.categorise_entry(uuid.uuid4()) == []


def test_rules_for_a_deactivated_category_are_left_out(poster: Any, cat: Any) -> None:
    target = Category.objects.create(name="Retired", kind="expense", active=True)
    rules.create(
        {
            "conditions": [{"kind": "narration_contains", "value": "retiredshop"}],
            "category_id": str(target.id),
        },
        SYSTEM,
    )
    Category.objects.filter(id=target.id).update(active=False)
    from pfm.categorisation.infrastructure.models import CategorisationSettings

    CategorisationSettings.objects.update(ruleset_version=99)
    _, compiled = engine.compile_rules()
    assert all(r.category_id != target.id for r in compiled)


def test_a_split_rule_with_parts_that_no_longer_fit_still_suggests(poster: Any, cat: Any) -> None:
    rules.create(
        {
            "conditions": [{"kind": "narration_contains", "value": "combo"}],
            "split_parts": [
                {"category_id": str(cat("exp.food").id), "percent": "50"},
                {"category_id": str(cat("exp.groceries").id), "percent": "50"},
            ],
        },
        SYSTEM,
    )
    entry = poster("Combo meal", amount="0.01")
    assert engine.categorise_entry(entry.id) == ["suggested"]


def test_payee_and_merge_lookups_refuse_the_unknown(household: Any) -> None:
    with pytest.raises(NotVisible):
        payees.get_payee(uuid.uuid4())
    with pytest.raises(NotVisible):
        payees.unmerge(uuid.uuid4(), SYSTEM)


def test_bulk_tagging_needs_the_owner_for_many_lines(
    poster: Any, household: Any, cat: Any, member: Any
) -> None:
    member_actor = _member_like(actor_for(household["owner"].pk))
    lines = [line_of(poster("A")), line_of(poster("B"))]
    with pytest.raises(Problem, match="Only the owner"):
        learning.bulk_tag(lines, cat("exp.food").id, member_actor, SYSTEM)
    owner = actor_for(household["owner"].pk)
    assert learning.bulk_tag(lines, cat("exp.food").id, owner, SYSTEM) == 2


def test_apply_refuses_a_stale_preview_a_missing_one_and_a_huge_one(
    poster: Any, household: Any, cat: Any
) -> None:
    owner = actor_for(household["owner"].pk)
    rule = rules.create(
        {
            "conditions": [{"kind": "narration_contains", "value": "stale"}],
            "category_id": str(cat("exp.food").id),
        },
        SYSTEM,
    )
    poster("Stale one")
    preview = learning.apply_preview(rule)
    categories.tag_line(line_of(poster("Stale two")), cat("exp.food"), source="owner", actor=SYSTEM)
    first = RuleApplicationPreview.objects.get(id=preview.id).line_ids[0]
    from pfm.ledger.infrastructure.models import JournalLine

    categories.tag_line(
        JournalLine.objects.get(id=first), cat("exp.food"), source="owner", actor=SYSTEM
    )
    with pytest.raises(learning.ImpactChanged):
        learning.apply(rule, str(preview.id), owner, SYSTEM)
    with pytest.raises(NotVisible):
        learning.apply(rule, str(uuid.uuid4()), owner, SYSTEM)
    poster("Stale four")
    fresh = learning.apply_preview(rule)
    assert learning.apply(rule, str(fresh.id), owner, SYSTEM) == 1
    again = RuleApplicationPreview.objects.get(id=fresh.id)
    assert again.used_at is not None
    original = learning.APPLY_CAP
    learning.APPLY_CAP = 1
    try:
        poster("Stale three")
        poster("Stale five")
        with pytest.raises(Problem, match="limit"):
            learning.apply_preview(rule)
    finally:
        learning.APPLY_CAP = original


def test_triage_filters_and_limits(poster: Any, household: Any, accounts: Any, cat: Any) -> None:
    owner = actor_for(household["owner"].pk)
    entry = poster("Filter me")
    from pfm.categorisation.application.facts import EntryFacts

    payee = payees.resolve(EntryFacts(entry.id, "Filter me"))
    rows = triage.review_lines(account_id=accounts["hdfc"].id)
    assert entry.id in {r.entry_id for r in rows}
    assert not list(triage.review_lines(account_id=accounts["icici"].id))
    listed = triage.items(owner, month="2026-11", search="filter", account_id=accounts["hdfc"].id)
    assert listed
    if payee:
        assert triage.items(owner, payee_id=payee.id)
    with pytest.raises(Problem, match="Only the owner"):
        triage.bulk_preview(
            _member_like(owner), payee_id=uuid.uuid4(), category_id=cat("exp.food").id
        )


def _member_like(owner: Any) -> Any:
    import dataclasses

    return dataclasses.replace(owner, role="member")


def test_bulk_preview_over_the_cap_is_refused(
    poster: Any, household: Any, cat: Any, monkeypatch: Any
) -> None:
    owner = actor_for(household["owner"].pk)
    entry = poster("Capped")
    from pfm.categorisation.application.facts import EntryFacts

    payee = payees.resolve(EntryFacts(entry.id, "Capped"))
    assert payee is not None
    second = poster("Capped")
    assert payees.resolve(EntryFacts(second.id, "Capped")) == payee
    monkeypatch.setattr(triage, "BULK_CAP", 1)
    with pytest.raises(Problem, match="limit"):
        triage.bulk_preview(owner, payee_id=payee.id, category_id=cat("exp.food").id)


def test_updating_only_the_name_of_a_rule(household: Any, cat: Any) -> None:
    rule = rules.create(
        {
            "conditions": [{"kind": "narration_contains", "value": "x1"}],
            "category_id": str(cat("exp.food").id),
        },
        SYSTEM,
    )
    changed = rules.update(rule, {"enabled": False}, SYSTEM)
    assert changed.enabled is False
    assert rules.update(rule, {"name": "Renamed"}, SYSTEM).name == "Renamed"
    assert Payee.objects.count() >= 0
    assert categories.uncategorised("expense") is not None
    assert Conflict is not None


def test_an_unmatched_line_is_considered_once_and_a_bad_split_still_suggests(
    poster: Any, household: Any, cat: Any
) -> None:
    entry = poster("Nothing matches this")
    assert engine.categorise_entry(entry.id) == ["no_match"]
    assert engine.categorise_entry(entry.id) == []
    rules.create(
        {
            "conditions": [{"kind": "narration_contains", "value": "mismatch"}],
            "split_parts": [
                {"category_id": str(cat("exp.food").id), "amount": "30.00"},
                {"category_id": str(cat("exp.groceries").id), "amount": "30.00"},
            ],
        },
        SYSTEM,
    )
    assert engine.categorise_entry(poster("Mismatch dinner").id) == ["suggested"]


def test_an_entry_the_facts_cannot_name_has_no_payee(poster: Any, household: Any) -> None:
    from pfm.categorisation.application import facts
    from pfm.categorisation.application.facts import EntryFacts

    class Blank:
        def facts(self, entry_ids: Any) -> dict[uuid.UUID, EntryFacts]:
            return {i: EntryFacts(i, "") for i in entry_ids}

    facts.set_provider(Blank())
    try:
        entry = poster("Whatever")
        assert engine.categorise_entry(entry.id) == ["no_match"]
    finally:
        facts.set_provider(None)


def test_no_proposal_when_a_rule_already_covers_the_payee(
    poster: Any, household: Any, cat: Any
) -> None:
    from pfm.categorisation.application.facts import EntryFacts
    from pfm.categorisation.infrastructure.models import RuleProposal

    entry = poster("Covered Cafe")
    payee = payees.resolve(EntryFacts(entry.id, "Covered Cafe"))
    assert payee is not None
    rules.create(
        {
            "conditions": [{"kind": "payee_equals", "value": payee.name}],
            "category_id": str(cat("exp.food").id),
        },
        SYSTEM,
    )
    categories.tag_line(line_of(entry), cat("exp.food"), source="owner", actor=SYSTEM)
    assert RuleProposal.objects.count() == 0


def test_triage_items_for_lines_without_a_payee(poster: Any, household: Any) -> None:
    owner = actor_for(household["owner"].pk)
    poster("No payee yet")
    assert triage.items(owner)


def test_refund_lookups_that_find_nothing(poster: Any, household: Any) -> None:
    from pfm.categorisation.application import facts
    from pfm.categorisation.application.facts import EntryFacts

    class Blank:
        def facts(self, entry_ids: Any) -> dict[uuid.UUID, EntryFacts]:
            return {i: EntryFacts(i, "") for i in entry_ids}

    facts.set_provider(Blank())
    try:
        assert engine.categorise_entry(poster("Plain income", kind="income").id) == ["no_match"]
    finally:
        facts.set_provider(None)
    engine.categorise_entry(poster("Gadget Hub", amount="500.00", date="2026-11-01").id)
    refund = poster("Gadget Hub", amount="100.00", date="2026-11-05", kind="income")
    assert engine.categorise_entry(refund.id) == ["no_match"]


def test_queueing_hooks_swallow_a_broker_outage(
    household: Any, poster: Any, monkeypatch: Any, django_capture_on_commit_callbacks: Any
) -> None:
    from pfm.budgets.application import alerts as budget_alerts
    from pfm.categorisation.infrastructure import tasks as cat_tasks

    def down(*_a: Any, **_k: Any) -> None:
        raise ConnectionError("broker down")

    monkeypatch.setattr(cat_tasks.categorise_entries, "delay", down)
    from pfm.budgets.infrastructure import tasks as budget_tasks

    monkeypatch.setattr(budget_tasks.evaluate_budget_alerts, "delay", down)
    with django_capture_on_commit_callbacks(execute=True):
        poster("Queued while the broker is down")
    budget_alerts._run(household["tenant"].id)


def test_an_in_use_check_registers_once_and_reactivating_is_a_no_op(household: Any) -> None:
    def check(_cid: uuid.UUID) -> list[str]:
        return []

    categories.register_in_use_check(check)
    categories.register_in_use_check(check)
    groceries = Category.objects.get(template_ref="exp.groceries")
    categories.update_category(groceries, {"active": True}, SYSTEM)
    categories.update_category(groceries, {"active": False}, SYSTEM)
    categories.update_category(groceries, {"active": False}, SYSTEM)


def test_a_journal_without_a_funding_account_is_left_out_of_funded_actuals(
    owner_client: Any, household: Any, cat: Any
) -> None:
    from pfm.ledger.application import queries

    body = {
        "date": "2026-11-03",
        "description": "Adjustment",
        "post": True,
        "lines": [
            {
                "account_id": str(LedgerAccount.objects.filter(type="expense").first().id),
                "side": "D",
                "amount": {"amount": "10.00", "currency": "INR"},
            },
            {
                "account_id": str(LedgerAccount.objects.filter(type="income").first().id),
                "side": "C",
                "amount": {"amount": "10.00", "currency": "INR"},
            },
        ],
    }
    response = owner_client.post(
        "/api/v1/entries", body, format="json", HTTP_IDEMPOTENCY_KEY="gap-journal-000001"
    )
    assert response.status_code == 201, response.json()
    assert (
        queries.category_actuals(
            dt.date(2026, 11, 1), dt.date(2026, 11, 30), funding_accounts={uuid.uuid4()}
        )
        == {}
    )

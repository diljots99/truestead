"""Triage, learning, apply-to-past and the HTTP API (T032-T036, T051-T053, T064-T068)."""

from __future__ import annotations

import datetime as dt
import uuid
from itertools import count
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.audit.application.services import SYSTEM
from pfm.categorisation.application import engine, learning, payees, rules, triage
from pfm.categorisation.infrastructure.models import (
    CategorisationRule,
    Correction,
    RuleProposal,
    Suggestion,
)
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import actor_for
from pfm.ledger.application import categories
from pfm.ledger.infrastructure.models import CategoryTag

pytestmark = pytest.mark.django_db
_keys = count(1)


def call(client: APIClient, method: str, url: str, body: Any = None) -> Any:
    kw: dict[str, Any] = {}
    if method in ("post", "put", "patch"):
        kw["HTTP_IDEMPOTENCY_KEY"] = f"k5-{next(_keys):016d}"
    return (
        getattr(client, method)(f"/api/v1{url}", body, format="json", **kw)
        if body is not None
        else getattr(client, method)(f"/api/v1{url}", **kw)
    )


def line_of(entry: Any) -> Any:
    return entry.lines.get(ledger_account__type__in=["expense", "income"])


def decide(owner: Any, entry: Any, cat_: Any) -> None:
    actor = actor_for(owner.pk)
    triage.decide(actor, SYSTEM, line_of(entry).id, action="set", category_id=cat_.id)


def test_review_list_includes_untagged_and_uncategorised_tagged(
    poster: Any, household: Any
) -> None:
    a, b, c = poster("Alpha"), poster("Beta"), poster("Gamma")
    categories.tag_line(
        line_of(b), categories.uncategorised("expense"), source="owner", actor=SYSTEM
    )
    decide(
        household["owner"],
        c,
        categories.uncategorised("expense").__class__.objects.get(template_ref="exp.food"),
    )
    ids = {ln.entry_id for ln in triage.review_lines()}
    assert ids == {a.id, b.id}
    assert {ln.entry_id for ln in triage.review_lines(search="alp")} == {a.id}
    assert {ln.entry_id for ln in triage.review_lines(month="2026-11")} == {a.id, b.id}
    assert not list(triage.review_lines(month="2026-09"))


def test_decisions_tag_with_audit_undo_skip_transfer_accept(
    poster: Any, household: Any, cat: Any
) -> None:
    actor = actor_for(household["owner"].pk)
    e = poster("Mystery")
    ln = line_of(e)
    assert triage.summary(actor)["count"] == 1
    assert triage.decide(actor, SYSTEM, ln.id, action="skip")["result"] == "skipped"
    assert triage.decide(actor, SYSTEM, ln.id, action="transfer")["result"] == "handoff"
    with pytest.raises(Problem):
        triage.decide(actor, SYSTEM, ln.id, action="set")
    with pytest.raises(NotVisible):
        triage.decide(actor, SYSTEM, ln.id, action="accept")
    with pytest.raises(Conflict):
        triage.decide(actor, SYSTEM, line_of(poster("Other")).id, action="undo")
    out = triage.decide(actor, SYSTEM, ln.id, action="set", category_id=cat("exp.food").id)
    assert out["result"] == "tagged"
    assert not list(triage.review_lines().filter(id=ln.id))
    undone = triage.decide(actor, SYSTEM, ln.id, action="undo")
    assert undone["category_id"] == str(categories.uncategorised("expense").id)
    triage.decide(actor, SYSTEM, ln.id, action="set", category_id=cat("exp.food").id)
    triage.decide(actor, SYSTEM, ln.id, action="set", category_id=cat("exp.travel").id)
    assert triage.decide(actor, SYSTEM, ln.id, action="undo")["category_id"] == str(
        cat("exp.food").id
    )
    assert CategoryTag.objects.filter(line=ln).count() == 5
    with pytest.raises(NotVisible):
        triage.decide(actor, SYSTEM, uuid.uuid4(), action="skip")


def test_accept_suggestion_and_split_handoff(poster: Any, household: Any, cat: Any) -> None:
    actor = actor_for(household["owner"].pk)
    e = poster("ATM CHARGES jan")
    engine.categorise_entry(e.id)
    items = triage.items(actor)
    assert items[0]["suggestion"]["category_id"] == str(cat("exp.fees").id)
    assert triage.decide(actor, SYSTEM, line_of(e).id, action="accept")["result"] == "tagged"
    assert Suggestion.objects.get(entry_id=e.id).state == "accepted"
    rules.create(
        {
            "conditions": [{"kind": "narration_contains", "value": "supermart"}],
            "split_parts": [
                {"category_id": str(cat("exp.groceries").id), "percent": "50"},
                {"category_id": str(cat("exp.shopping").id), "percent": "50"},
            ],
        },
        SYSTEM,
    )
    s = poster("Supermart")
    engine.categorise_entry(s.id)
    got = triage.decide(actor, SYSTEM, line_of(s).id, action="accept")
    assert got["result"] == "split" and len(got["parts"]) == 2


def test_items_rank_choices_by_payee_history_and_count_same_payee(
    poster: Any, household: Any, cat: Any
) -> None:
    actor = actor_for(household["owner"].pk)
    done = poster("Rahul Stores")
    for e in (done, poster("Rahul Stores"), poster("Rahul Stores")):
        engine.categorise_entry(e.id)
    decide(household["owner"], done, cat("exp.groceries"))
    rows = triage.items(actor, sort="amount", limit=10)
    assert rows and rows[0]["same_payee_count"] == 2
    assert rows[0]["choices"][0]["name"] == "Groceries"
    assert triage.items(actor, month="2026-11", search="rahul", offset=1, limit=1)


def test_bulk_preview_apply_with_stale_token_and_owner_only(
    poster: Any, household: Any, cat: Any, member: Any
) -> None:
    actor = actor_for(household["owner"].pk)
    entries = [poster("Kirana Mart") for _ in range(4)]
    for e in entries:
        engine.categorise_entry(e.id)
    pid = payees.current_payee(entries[0].id).id  # type: ignore[union-attr]
    preview = triage.bulk_preview(actor, payee_id=pid, category_id=cat("exp.groceries").id)
    assert preview["count"] == 4 and preview["locked"] == 0
    decide(household["owner"], entries[0], cat("exp.food"))  # the set changed
    with pytest.raises(learning.ImpactChanged):
        triage.bulk_apply(actor, SYSTEM, uuid.UUID(preview["token"]))
    fresh = triage.bulk_preview(actor, payee_id=pid, category_id=cat("exp.groceries").id)
    assert triage.bulk_apply(actor, SYSTEM, uuid.UUID(fresh["token"])) == {"changed": 3}
    with pytest.raises(NotVisible):
        triage.bulk_apply(actor, SYSTEM, uuid.UUID(fresh["token"]))  # single use
    _, membership = member
    member_actor = actor_for(membership.user_id)
    with pytest.raises(Problem):
        triage.bulk_preview(member_actor, payee_id=pid, category_id=cat("exp.groceries").id)


def test_correction_creates_proposal_and_accepting_it_makes_a_learned_rule(
    poster: Any, household: Any, cat: Any
) -> None:
    first, second = poster("Corner Cafe", amount="90.00"), poster("Corner Cafe", amount="95.00")
    for e in (first, second):
        engine.categorise_entry(e.id)
    decide(household["owner"], first, cat("exp.food.restaurants"))
    corr = Correction.objects.get()
    assert corr.direction == "first_tag" and corr.payee_id is not None
    proposal = RuleProposal.objects.get()
    assert proposal.conditions[0] == {"kind": "payee_equals", "value": "Corner Cafe"}
    assert not proposal.conflict_flag
    decide(household["owner"], second, cat("exp.food.restaurants"))
    assert RuleProposal.objects.count() == 1  # no duplicate pending proposal
    rule = learning.accept(proposal, {}, SYSTEM)
    assert rule.origin == "learned" and rule.learned_from_correction_id == corr.id
    with pytest.raises(Conflict):
        learning.accept(proposal, {}, SYSTEM)
    with pytest.raises(Conflict):
        learning.dismiss(proposal, SYSTEM)
    third = poster("Corner Cafe", amount="99.00")
    engine.categorise_entry(third.id)
    assert CategoryTag.objects.get(line=line_of(third)).rule_id == rule.id
    # a recategorisation records direction and a covered payee gets no second proposal
    decide(household["owner"], third, cat("exp.travel"))
    assert Correction.objects.filter(direction="recategorised").count() == 1


def test_conflicting_history_offers_alternatives_and_dismiss_and_expiry(
    poster: Any, household: Any, cat: Any, fixed_clock: Any
) -> None:
    entries = [poster("Market Hall", amount=a) for a in ("10.00", "12.00", "14.00", "500.00")]
    for e in entries:
        engine.categorise_entry(e.id)
    for e in entries[:3]:
        decide(household["owner"], e, cat("exp.groceries"))
    RuleProposal.objects.all().delete()
    decide(household["owner"], entries[3], cat("exp.shopping"))
    proposal = RuleProposal.objects.get()
    assert proposal.conditions[2]["kind"] == "amount_between" or proposal.conflict_flag
    assert proposal.alternatives
    learning.dismiss(proposal, SYSTEM)
    assert learning.list_proposals("dismissed")
    p2 = RuleProposal.objects.create(
        name="x",
        conditions=proposal.conditions,
        category_id=cat("exp.food").id,
        expires_at=dt.datetime(2020, 1, 1, tzinfo=dt.UTC),
    )
    assert learning.expire_old() == 1
    p2.refresh_from_db()
    assert p2.state == "expired"
    with pytest.raises(NotVisible):
        learning.get_proposal(uuid.uuid4())


def test_assistant_proposal_takes_effect_only_after_accept(poster: Any, cat: Any) -> None:
    proposal = learning.create_assistant_proposal(
        {
            "conditions": [{"kind": "narration_contains", "value": "chai"}],
            "category_id": str(cat("exp.food").id),
        },
        SYSTEM,
    )
    assert not CategorisationRule.objects.exists()
    entry = poster("chai point")
    engine.categorise_entry(entry.id)
    assert not CategoryTag.objects.exists()
    rule = learning.accept(proposal, {}, SYSTEM)
    assert rule.origin == "assistant"
    with pytest.raises(rules.InvalidRule):
        learning.create_assistant_proposal(
            {"conditions": [], "category_id": str(cat("exp.food").id)}, SYSTEM
        )
    with pytest.raises(rules.InvalidRule):
        learning.create_assistant_proposal(
            {
                "conditions": [{"kind": "payee_equals", "value": "a"}],
                "category_id": str(uuid.uuid4()),
            },
            SYSTEM,
        )


def test_apply_to_past_previews_applies_and_leaves_locked_alone(
    poster: Any, household: Any, cat: Any
) -> None:
    actor = actor_for(household["owner"].pk)
    entries = [poster("Quick Chai", date=d) for d in ("2026-09-02", "2026-10-02", "2026-11-02")]
    rule = rules.create(
        {
            "conditions": [{"kind": "narration_contains", "value": "quick chai"}],
            "category_id": str(cat("exp.food").id),
        },
        SYSTEM,
    )
    from pfm.ledger.application import periods

    periods.set_locking(True, actor, SYSTEM)
    periods.lock("2026-09", actor, SYSTEM)
    preview = learning.apply_preview(rule)
    assert len(preview.line_ids) == 2 and preview.locked_count == 1  # type: ignore[attr-defined]
    assert learning.apply(rule, str(preview.id), actor, SYSTEM) == 2
    assert CategoryTag.objects.filter(line=line_of(entries[0])).count() == 0
    with pytest.raises(NotVisible):
        learning.apply(rule, str(preview.id), actor, SYSTEM)
    with pytest.raises(NotVisible):
        learning.apply(rule, str(uuid.uuid4()), actor, SYSTEM)
    split = CategorisationRule.objects.create(
        name="s", conditions=[], split_parts=[{}], specificity=0
    )
    with pytest.raises(Problem):
        learning.apply_preview(split)
    stale_preview = learning.apply_preview(rule)  # nothing left to change
    assert stale_preview.line_ids == []


def test_api_rules_triage_proposals_payees_and_explanation(
    owner_client: APIClient, poster: Any, cat: Any, household: Any
) -> None:
    c = owner_client
    created = call(
        c,
        "post",
        "/categorisation/rules",
        {
            "conditions": [{"kind": "narration_contains", "value": "tea"}],
            "category_id": str(cat("exp.food").id),
        },
    )
    assert created.status_code == 201
    rid = created.json()["id"]
    assert call(c, "get", f"/categorisation/rules/{rid}").json()["usage_count"] == 0
    assert call(c, "get", "/categorisation/rules?origin=owner&enabled=true").json()["results"]
    assert call(c, "get", "/categorisation/rules?enabled=false").json()["results"] == []
    assert (
        call(c, "patch", f"/categorisation/rules/{rid}", {"enabled": False}).json()["enabled"]
        is False
    )
    assert (
        call(c, "put", "/categorisation/rules/order", {"rule_ids": [rid]}).json()[0]["pinned_rank"]
        == 1
    )
    bad = call(c, "post", "/categorisation/rules", {"conditions": []})
    assert bad.status_code == 400 or bad.status_code == 422
    test = call(
        c, "post", "/categorisation/rules/test", {"narration": "UPI TO ZOMATO", "payee": "Zomato"}
    )
    assert test.status_code == 200 and test.json()["winner"]["name"] == "Zomato"
    starters = call(c, "get", "/categorisation/starter-rules").json()["results"]
    assert len(starters) > 20
    assert (
        call(c, "patch", "/categorisation/starter-rules/zomato", {"enabled": False}).json()[
            "enabled"
        ]
        is False
    )
    assert (
        call(c, "put", "/categorisation/settings", {"auto_apply_high": False}).json()[
            "auto_apply_high"
        ]
        is False
    )
    assert call(c, "get", "/categorisation/settings").status_code == 200

    entry = poster("Mystery shop")
    engine.categorise_entry(entry.id)
    assert call(c, "get", "/triage/summary").json()["count"] == 1
    items = call(c, "get", "/triage/items?sort=amount&limit=5&month=2026-11&q=myst").json()[
        "results"
    ]
    assert len(items) == 1
    dec = call(
        c,
        "post",
        "/triage/decisions",
        {
            "decisions": [
                {
                    "line_id": items[0]["line_id"],
                    "action": "set",
                    "category_id": str(cat("exp.food").id),
                }
            ]
        },
    )
    assert dec.json()["results"][0]["result"] == "tagged"
    proposals = call(c, "get", "/categorisation/rule-proposals").json()["results"]
    assert proposals
    pid = proposals[0]["id"]
    assert call(c, "post", f"/categorisation/rule-proposals/{pid}/accept", {}).status_code == 201
    made = call(
        c,
        "post",
        "/categorisation/rule-proposals",
        {
            "conditions": [{"kind": "payee_equals", "value": "X"}],
            "category_id": str(cat("exp.food").id),
        },
    )
    assert made.status_code == 201
    assert (
        call(
            c, "post", f"/categorisation/rule-proposals/{made.json()['id']}/dismiss", {}
        ).status_code
        == 204
    )
    expl = call(c, "get", f"/entries/{entry.id}/categorisation").json()
    assert expl[0]["history"][0]["source"] == "owner"

    p1 = poster("Pay One")
    p2 = poster("Pay Two")
    for e in (p1, p2):
        engine.categorise_entry(e.id)
    plist = call(c, "get", "/payees").json()["results"]
    by = {p["name"]: p["id"] for p in plist}
    assert (
        call(c, "patch", f"/payees/{by['Pay One']}", {"is_person": True}).json()["is_person"]
        is True
    )
    merged = call(c, "post", f"/payees/{by['Pay One']}/merge", {"into_payee_id": by["Pay Two"]})
    assert merged.status_code == 201
    assert (
        call(c, "post", f"/payees/merges/{merged.json()['merge_id']}/undo", {}).status_code == 204
    )

    bulk = [poster("Bulk Shop") for _ in range(3)]
    for e in bulk:
        engine.categorise_entry(e.id)
    bp = payees.current_payee(bulk[0].id)
    prev = call(
        c,
        "post",
        "/triage/bulk-preview",
        {"payee_id": str(bp.id), "category_id": str(cat("exp.groceries").id)},
    )  # type: ignore[union-attr]
    assert prev.status_code == 200
    applied = call(c, "post", "/triage/bulk-apply", {"preview_id": prev.json()["token"]})
    assert applied.json()["changed"] >= 1
    rp = call(c, "post", f"/categorisation/rules/{rid}/apply-preview", {})
    assert rp.status_code == 200
    ra = call(c, "post", f"/categorisation/rules/{rid}/apply", {"preview_id": rp.json()["token"]})
    assert ra.status_code == 200
    assert call(c, "delete", f"/categorisation/rules/{rid}").status_code == 204
    assert (
        call(
            c, "post", "/triage/decisions", {"decisions": [{"line_id": "nope", "action": "skip"}]}
        ).status_code
        == 422
    )


def test_members_see_only_their_lines_and_cannot_change_rules(
    household: Any, member: Any, poster: Any, cat: Any
) -> None:
    client, _ = member
    entry = poster("Hidden spend")  # on HDFC, which the member does not hold
    assert call(client, "get", "/categorisation/rules").status_code == 403
    assert call(client, "post", "/categorisation/rules", {}).status_code == 403
    assert call(client, "get", f"/entries/{entry.id}/categorisation").status_code == 404
    assert call(client, "get", "/triage/items").json()["results"] == []
    assert call(client, "get", "/categorisation/settings").status_code == 200
    assert (
        call(client, "put", "/categorisation/settings", {"auto_apply_high": False}).status_code
        == 403
    )
    assert call(client, "get", "/categorisation/rule-proposals").status_code == 403
    assert call(client, "get", "/triage/summary").json()["count"] == 0


def test_cross_household_rules_are_invisible(
    owner_client: APIClient, other_household: Any, cat: Any
) -> None:
    from pfm.common import tenancy

    created = call(
        owner_client,
        "post",
        "/categorisation/rules",
        {
            "conditions": [{"kind": "payee_equals", "value": "A"}],
            "category_id": str(cat("exp.food").id),
        },
    )
    rid = created.json()["id"]
    other = APIClient()
    other.force_authenticate(other_household["owner"])
    tenancy.activate_tenant(other_household["tenant"].id)
    assert call(other, "get", f"/categorisation/rules/{rid}").status_code == 404
    assert call(other, "get", "/categorisation/rules").json()["results"] == []


def test_triage_items_filter_by_payee_and_account_over_http(
    owner_client: APIClient, poster: Any, accounts: Any
) -> None:
    from pfm.categorisation.application.facts import EntryFacts

    entry = poster("Filter shop")
    payee = payees.resolve(EntryFacts(entry.id, "Filter shop"))
    assert payee is not None
    url = f"/triage/items?payee_id={payee.id}&account_id={accounts['hdfc'].id}"
    assert call(owner_client, "get", url).status_code == 200


def test_an_assistant_may_only_propose_with_the_propose_scope(
    owner_client: APIClient, household: Any, cat: Any
) -> None:
    from pfm.categorisation.infrastructure.models import RuleProposal
    from pfm.ingestion.application import assistant

    owner = actor_for(household["owner"].pk)
    body = {
        "conditions": [{"kind": "narration_contains", "value": "asst shop"}],
        "category_id": str(cat("exp.groceries").id),
    }
    _, narrow = assistant.create_grant(owner, SYSTEM, client_name="reader", scopes=["readers:read"])
    _, wide = assistant.create_grant(
        owner, SYSTEM, client_name="rules", scopes=["categorisation.propose"]
    )
    anon = APIClient()
    refused = anon.post(
        "/api/v1/categorisation/rule-proposals",
        body,
        format="json",
        HTTP_AUTHORIZATION=f"Bearer {narrow}",
    )
    assert refused.status_code == 403
    allowed = anon.post(
        "/api/v1/categorisation/rule-proposals",
        body,
        format="json",
        HTTP_AUTHORIZATION=f"Bearer {wide}",
    )
    assert allowed.status_code == 201
    row = RuleProposal.objects.get(id=allowed.json()["id"])
    assert row.source == "assistant" and row.state == "pending"
    assert CategorisationRule.objects.filter(name__icontains="asst").count() == 0
    listed = owner_client.get("/api/v1/categorisation/rule-proposals").json()["results"]
    assert [p["id"] for p in listed] == [str(row.id)]


def test_a_single_payee_can_be_read(owner_client: APIClient, poster: Any) -> None:
    from pfm.categorisation.application.facts import EntryFacts

    payee = payees.resolve(EntryFacts(poster("Single Cafe").id, "Single Cafe"))
    assert payee is not None
    got = call(owner_client, "get", f"/payees/{payee.id}")
    assert got.status_code == 200 and got.json()["name"] == payee.name

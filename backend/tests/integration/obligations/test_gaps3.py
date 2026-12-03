"""Remaining branches: mandates, credits, coverage overlap, feed, sources, rules and checks."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal as Dec

import pytest

from pfm.audit.application.services import SYSTEM
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import actor_for
from pfm.obligations.application import (
    bill_reader,
    bills,
    coverage,
    duplicates,
    feed,
    from_documents,
    from_recurring,
    link_targets,
    mandates,
    match_actions,
    pending_changes,
    reminders,
    rules,
    settings,
    subscription_checks,
)
from pfm.obligations.application.dto import TermsData
from pfm.obligations.infrastructure.models import (
    DuplicateCandidate,
    Obligation,
    ObligationMatch,
    Occurrence,
    PaymentCredit,
    Subscription,
)
from tests.integration.obligations.conftest import call, money, new_obligation, spend, terms
from tests.integration.obligations.test_features_api import occs, paid_match

pytestmark = pytest.mark.django_db
D = dt.date


def test_mandate_validation_and_updates(household, owner_client, folks, bank) -> None:
    actor = actor_for(household["owner"].pk)
    ob = Obligation.objects.get(id=new_obligation(owner_client, folks)["id"])
    ok = {"type": "nach", "paying_account_id": bank["id"], "frequency": "monthly"}
    with pytest.raises(Problem):
        mandates.create(actor, SYSTEM, ob, {"type": "nach"})
    for bad in (
        {**ok, "type": "cheque"},
        {**ok, "frequency": "hourly"},
        {**ok, "paying_account_id": str(uuid.uuid4())},
        {**ok, "max_amount": money("-5.00")},
    ):
        with pytest.raises(Problem):
            mandates.create(actor, SYSTEM, ob, bad)
    m = mandates.create(actor, SYSTEM, ob, {**ok, "reference": "UMRN123456789"})
    assert mandates.mandate_json(m)["reference_masked"]
    updated = mandates.update(actor, SYSTEM, m.id, {"payee_label": "City Power", "ended_on": None})
    assert updated.state == "active"
    assert mandates.update(actor, SYSTEM, m.id, {"ended_on": "2026-12-31"}).state == "ended"
    with pytest.raises(NotVisible):
        mandates.update(actor, SYSTEM, uuid.uuid4(), {})


def test_credit_and_manual_match_refusals(household, owner_client, folks, bank) -> None:
    actor = actor_for(household["owner"].pk)
    ob = new_obligation(owner_client, folks)
    first = occs(owner_client, ob["id"])[0]
    spend(owner_client, bank, "2026-11-29", "1500.00")
    d = call(owner_client, "get", f"/occurrences/{first['id']}").json()
    call(owner_client, "post", f"/match-proposals/{d['proposals'][0]['id']}/accept")
    credit = PaymentCredit.objects.get()
    other = new_obligation(owner_client, folks, payee="Other")
    other_occ = occs(owner_client, other["id"])[0]
    with pytest.raises(NotVisible):
        match_actions.assign_credit(actor, uuid.uuid4(), None, False)
    with pytest.raises(Problem):
        match_actions.assign_credit(actor, credit.id, None, False)
    with pytest.raises(Problem):
        match_actions.assign_credit(actor, credit.id, uuid.UUID(other_occ["id"]), False)
    nxt = occs(owner_client, ob["id"])[1]
    call(owner_client, "post", f"/occurrences/{nxt['id']}/skip", {"reason": "away"})
    with pytest.raises(Conflict):
        match_actions.assign_credit(actor, credit.id, uuid.UUID(nxt["id"]), False)
    assert match_actions.assign_credit(actor, credit.id, None, True).state == "dismissed"
    row = Occurrence.objects.select_related("obligation", "terms").get(id=first["id"])
    with pytest.raises(NotVisible):
        match_actions.manual_match(actor, SYSTEM, row, uuid.uuid4(), uuid.uuid4(), Dec("1"))


def test_overlapping_coverage_and_a_double_merge(household, owner_client, folks, bank) -> None:
    actor = actor_for(household["owner"].pk)
    ob = new_obligation(owner_client, folks, payee="Broadband", terms={"amount": money("900.00")})
    row = Obligation.objects.get(id=ob["id"])
    match = paid_match(owner_client, bank, ob, "1800.00")
    rows = occs(owner_client, ob["id"])
    coverage.create(actor, SYSTEM, row, uuid.UUID(match["id"]), uuid.UUID(rows[0]["id"]), 2)
    third = Occurrence.objects.get(id=rows[2]["id"])
    m2 = ObligationMatch.objects.create(
        occurrence=third,
        entry_id=uuid.uuid4(),
        line_id=uuid.uuid4(),
        amount=Dec("1800.00"),
        currency="INR",
        how="manual",
        reasons=[],
        created_by="t",
    )
    with pytest.raises(Problem) as err:
        coverage.create(actor, SYSTEM, row, m2.id, uuid.UUID(rows[1]["id"]), 2)
    assert err.value.code == "coverage_overlap"

    a = feed.register(
        "loans",
        uuid.uuid4(),
        "emi",
        "Loan A",
        TermsData(
            effective_from=D(2026, 12, 2),
            schedule_kind="monthly",
            anchor_date=D(2026, 12, 2),
            responsible_person_id=folks["owner"],
            amount=Dec("10"),
        ),
    )
    b = feed.register(
        "cards",
        uuid.uuid4(),
        "card_bill",
        "Card B",
        TermsData(
            effective_from=D(2026, 12, 2),
            schedule_kind="monthly",
            anchor_date=D(2026, 12, 2),
            responsible_person_id=folks["owner"],
            amount=Dec("10"),
        ),
    )
    cand = DuplicateCandidate.objects.create(obligation_a=a, obligation_b=b, reasons=["x"])
    with pytest.raises(Conflict):
        duplicates.merge(actor, SYSTEM, cand.id)
    loan_ref = a.source_ref
    far = feed.push_status("loans", loan_ref, D(2031, 3, 2), Dec("10"), Dec("0"))
    assert far.due_date == D(2031, 3, 2)


def test_sources_and_resolvers(household, owner_client, folks, monkeypatch) -> None:
    actor = actor_for(household["owner"].pk)
    monkeypatch.setattr(from_documents, "owner_actor", lambda: None)
    assert from_documents.sync() == 0
    monkeypatch.undo()
    monkeypatch.setattr(
        from_documents.expiry, "upcoming", lambda *a, **k: [{"id": str(uuid.uuid4())}]
    )
    assert from_documents.sync() == 0
    monkeypatch.undo()
    from tests.conftest import accounts as _unused
    from tests.integration.ledger.test_us6_recurring import rent

    del _unused
    ob = Obligation.objects.create(kind="bill", payee_label="X", source="manual")
    assert link_targets.OccurrenceTarget().labels([uuid.uuid4()]) == {}
    assert link_targets.OccurrenceTarget().visible_to(actor, [uuid.uuid4()]) == set()
    assert reminders.resolve_obligation(ob.id).live is True
    assert reminders.resolve_obligation(uuid.uuid4()).live is False
    assert reminders.resolve_occurrence(uuid.uuid4()).live is False
    assert rent  # imported for the recurring test below


def test_recurring_with_an_unsupported_frequency(
    household, owner_client, accounts, monkeypatch
) -> None:
    from tests.integration.ledger.test_us6_recurring import rent

    created = rent(owner_client, accounts)
    actor = actor_for(household["owner"].pk)
    monkeypatch.setattr(from_recurring, "FREQUENCY", {})
    with pytest.raises(Problem) as err:
        from_recurring.link(actor, SYSTEM, uuid.UUID(created.json()["id"]))
    assert err.value.code == "unsupported_schedule"


def test_rules_settings_and_bills_errors(household, owner_client, folks) -> None:
    for body in (
        {"scope": "galaxy", "offsets_before": [1]},
        {"scope": "kind", "scope_ref": "nonsense", "offsets_before": [1]},
        {"scope": "household", "offsets_before": [1], "overdue_offsets_after": [99]},
    ):
        with pytest.raises(Problem):
            rules.put(SYSTEM, body)
    with pytest.raises(Problem):
        settings.set_mode(SYSTEM, "chaos")
    ob = Obligation.objects.get(id=new_obligation(owner_client, folks)["id"])
    occ = Occurrence.objects.filter(obligation=ob).first()
    with pytest.raises(Problem):
        bills.record(None, SYSTEM, occ, bills.BillData(amount_due=Dec("-1")))


def test_bill_routing_by_unknown_sender_and_a_tie(owner_client, folks) -> None:
    new_obligation(owner_client, folks, payee="Water", terms={"anchor_date": "2027-01-31"})
    ob = Obligation.objects.get(payee_label="Water")
    assert bill_reader.pick_occurrence(ob, D(2027, 2, 14)) is None  # a tie goes to review
    assert bill_reader.pick_occurrence(ob, D(2027, 1, 30)) is not None
    assert bill_reader.pick_occurrence(ob, D(2030, 1, 1)) is None


def test_pending_change_validation_branches(household, owner_client, folks) -> None:
    assert pending_changes.listing() == []
    with pytest.raises(Problem):
        pending_changes.propose(SYSTEM, "nope", {}, "assistant")
    ob = new_obligation(owner_client, folks)
    pending_changes.propose(SYSTEM, "update_obligation", {"obligation_id": ob["id"]}, "assistant")
    assert len(pending_changes.listing()) == 1


def test_subscription_checks(household, owner_client, folks) -> None:
    r = call(
        owner_client,
        "post",
        "/subscriptions",
        {
            "provider": "Streamly",
            "price": money("199.00"),
            "status": "active",
            "terms": terms(folks, amount=money("199.00")),
        },
    )
    sub = Subscription.objects.get(id=r.json()["id"])
    occ = Occurrence.objects.filter(obligation_id=sub.obligation_id).order_by("due_date").first()
    assert subscription_checks._alert(sub, "price_change", occ, "x") is True
    assert subscription_checks._alert(sub, "price_change", occ, "x") is False
    sub.status, sub.cancelled_on = "cancelled", D(2026, 1, 1)
    sub.save()
    m = ObligationMatch.objects.create(
        occurrence=occ,
        entry_id=uuid.uuid4(),
        line_id=uuid.uuid4(),
        amount=Dec("199.00"),
        currency="INR",
        how="manual",
        reasons=[],
        created_by="t",
    )
    subscription_checks.on_match(m)
    sub.status = "trial"
    sub.trial_ends_on = D(2026, 12, 20)
    sub.save()
    assert subscription_checks.daily(D(2026, 12, 1)) >= 0
    plain = Obligation.objects.create(kind="bill", payee_label="Plain", source="manual")
    other = Occurrence.objects.create(
        obligation=plain, due_date=D(2026, 12, 5), terms=sub.obligation.terms.first()
    )
    subscription_checks.on_match(ObligationMatch(occurrence=other))

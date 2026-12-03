"""Error and edge branches of coverage, subscriptions, matching and duplicates."""

from __future__ import annotations

import uuid
from decimal import Decimal as Dec

import pytest

from pfm.audit.application.services import SYSTEM
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import actor_for
from pfm.obligations.application import coverage, matching, subscriptions
from pfm.obligations.infrastructure.models import Obligation, ObligationMatch, Subscription
from tests.integration.obligations.conftest import call, money, new_obligation, spend, terms
from tests.integration.obligations.test_features_api import occs, paid_match

pytestmark = pytest.mark.django_db


def test_coverage_refusals(household, owner_client, folks, bank) -> None:
    actor = actor_for(household["owner"].pk)
    ob = new_obligation(owner_client, folks, payee="Broadband", terms={"amount": money("900.00")})
    row = Obligation.objects.get(id=ob["id"])
    match = paid_match(owner_client, bank, ob, "1800.00")
    first = occs(owner_client, ob["id"])[0]
    fid, mid = uuid.UUID(first["id"]), uuid.UUID(match["id"])
    with pytest.raises(Problem):
        coverage.create(actor, SYSTEM, row, mid, fid, 1)
    with pytest.raises(NotVisible):
        coverage.create(actor, SYSTEM, row, uuid.uuid4(), fid, 2)
    with pytest.raises(NotVisible):
        coverage.create(actor, SYSTEM, row, mid, uuid.uuid4(), 2)
    with pytest.raises(Problem) as short:
        coverage.create(actor, SYSTEM, row, mid, fid, 60)
    assert short.value.code == "not_enough_periods"
    skipped = occs(owner_client, ob["id"])[1]
    call(owner_client, "post", f"/occurrences/{skipped['id']}/skip", {"reason": "away"})
    with pytest.raises(Problem) as bad:
        coverage.create(actor, SYSTEM, row, mid, fid, 2)
    assert bad.value.code == "invalid_periods"
    with pytest.raises(NotVisible):
        coverage.void(actor, SYSTEM, uuid.uuid4())


def test_unmatch_voids_the_coverage_it_paid_for(household, owner_client, folks, bank) -> None:
    ob = new_obligation(owner_client, folks, payee="Broadband", terms={"amount": money("900.00")})
    match = paid_match(owner_client, bank, ob, "1800.00")
    first = occs(owner_client, ob["id"])[0]
    r = call(
        owner_client,
        "post",
        f"/obligations/{ob['id']}/advance-coverage",
        {"match_id": match["id"], "first_occurrence_id": first["id"], "periods_covered": 2},
    )
    assert r.status_code == 201, r.json()
    # a second coverage over the same months overlaps
    other = call(
        owner_client,
        "post",
        f"/obligations/{ob['id']}/advance-coverage",
        {"match_id": match["id"], "first_occurrence_id": first["id"], "periods_covered": 2},
    )
    assert other.status_code == 409
    call(owner_client, "delete", f"/matches/{match['id']}")
    assert call(owner_client, "get", f"/occurrences/{first['id']}").json()["coverage"] is None


def test_subscription_state_machine(household, owner_client, folks) -> None:
    actor = actor_for(household["owner"].pk)
    import datetime as dt

    from pfm.obligations.application.dto import TermsData

    t = TermsData(
        effective_from=dt.date(2026, 12, 5),
        schedule_kind="monthly",
        anchor_date=dt.date(2026, 12, 5),
        responsible_person_id=folks["owner"],
    )
    sub = subscriptions.create(
        actor,
        SYSTEM,
        provider="Streamly",
        plan="Basic",
        price=Dec("199.00"),
        currency="INR",
        status="trial",
        started_on=None,
        trial_ends_on=dt.date(2026, 12, 20),
        payment_method_label=None,
        category_id=None,
        terms=t,
    )
    with pytest.raises(Problem):
        subscriptions.create(
            actor,
            SYSTEM,
            provider=None,
            plan=None,
            price=None,
            currency="INR",
            status="active",
            started_on=None,
            trial_ends_on=None,
            payment_method_label=None,
            category_id=None,
            terms=t,
        )
    with pytest.raises(Problem):
        subscriptions.create(
            actor,
            SYSTEM,
            provider="X",
            plan=None,
            price=Dec("1"),
            currency="INR",
            status="paused",
            started_on=None,
            trial_ends_on=None,
            payment_method_label=None,
            category_id=None,
            terms=t,
        )
    with pytest.raises(Problem):
        subscriptions.create(
            actor,
            SYSTEM,
            provider="X",
            plan=None,
            price=Dec("1"),
            currency="INR",
            status="active",
            started_on=None,
            trial_ends_on=None,
            payment_method_label=None,
            category_id=None,
            terms=t,
            proposal_id=uuid.uuid4(),
        )
    with pytest.raises(NotVisible):
        subscriptions.get(actor, uuid.uuid4())
    sub = subscriptions.update(
        actor, SYSTEM, sub, {"plan": "Plus", "trial_ends_on": dt.date(2026, 12, 25)}
    )
    assert sub.plan == "Plus"
    with pytest.raises(Conflict):
        subscriptions.update(actor, SYSTEM, sub, {"status": "paused"})
    sub = subscriptions.update(actor, SYSTEM, sub, {"status": "active"})
    sub = subscriptions.update(actor, SYSTEM, sub, {"status": "paused"})
    sub = subscriptions.update(actor, SYSTEM, sub, {"status": "active", "price": Dec("249.00")})
    assert subscriptions.current_price(sub).price == Dec("249.00")
    with pytest.raises(Problem) as need:
        subscriptions.update(actor, SYSTEM, sub, {"status": "cancelled"})
    assert need.value.code == "cancel_date_required"
    sub = subscriptions.update(
        actor, SYSTEM, sub, {"status": "cancelled", "cancelled_on": dt.date(2026, 12, 10)}
    )
    sub = subscriptions.update(actor, SYSTEM, sub, {"status": "active", "price": Dec("299.00")})
    assert sub.status == "active" and sub.cancelled_on is None
    assert subscriptions.listing(actor, "active", None)["items"]
    assert subscriptions.resolve_for_alert(sub.id).live
    assert not subscriptions.resolve_for_alert(uuid.uuid4()).live


def test_answering_alerts(household, owner_client, folks) -> None:
    from pfm.obligations.infrastructure.models import SubscriptionAlertState

    actor = actor_for(household["owner"].pk)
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
    assert r.status_code == 201, r.json()
    sub = Subscription.objects.get(id=r.json()["id"])
    alert = SubscriptionAlertState.objects.create(
        subscription=sub, kind="renewal_missing", detail={}
    )
    with pytest.raises(NotVisible):
        subscriptions.answer_alert(actor, SYSTEM, uuid.uuid4(), "ignored", None)
    with pytest.raises(Problem):
        subscriptions.answer_alert(actor, SYSTEM, alert.id, "nonsense", None)
    out = subscriptions.answer_alert(actor, SYSTEM, alert.id, "cancelled", None)
    assert out.status == "cancelled"
    other = SubscriptionAlertState.objects.create(subscription=sub, kind="price_change", detail={})
    subscriptions.answer_alert(actor, SYSTEM, other.id, "acknowledged", Dec("350.00"))


def test_matching_edges(household, owner_client, folks, bank) -> None:
    ob = new_obligation(owner_client, folks, payee="City Power")
    occ = occs(owner_client, ob["id"])[0]
    spend(owner_client, bank, "2026-11-30", "1200.00")
    m = ObligationMatch.objects.get(occurrence_id=occ["id"])
    assert matching.allocated(m.line_id) == Dec("1200.00")
    from pfm.obligations.infrastructure.models import Occurrence

    row = Occurrence.objects.select_related("obligation", "terms").get(id=occ["id"])
    with pytest.raises(matching.UnknownLine):
        matching.create_match(row, uuid.uuid4(), uuid.uuid4(), Dec("1"), "manual", [], SYSTEM)
    with pytest.raises(Problem):
        matching.create_match(row, m.entry_id, m.line_id, Dec("0"), "manual", [], SYSTEM)
    with pytest.raises(matching.LineAlreadyAllocated):
        matching.create_match(row, m.entry_id, m.line_id, Dec("1200.00"), "manual", [], SYSTEM)
    assert matching.try_match_occurrence(row) == (0, 0)
    matching.void_match(m, "coverage_removed", SYSTEM)
    assert matching.void_match(m, "owner", SYSTEM).state == "voided"


def test_duplicate_dismiss_unknown(household, owner_client) -> None:
    from pfm.obligations.application import duplicates

    actor = actor_for(household["owner"].pk)
    with pytest.raises(NotVisible):
        duplicates.merge(actor, SYSTEM, uuid.uuid4())


def test_connector_update_and_coverage_changes(household, owner_client, folks, bank) -> None:
    ob = new_obligation(owner_client, folks, payee="Broadband", terms={"amount": money("900.00")})
    bad = [
        ("update_obligation", {"obligation_id": "nope"}),
        ("create_coverage", {}),
        (
            "create_coverage",
            {"obligation_id": ob["id"], "match_id": ob["id"], "first_occurrence_id": ob["id"]},
        ),
        ("mystery", {}),
    ]
    for kind, payload in bad:
        r = call(
            owner_client, "post", "/connector/pending-changes", {"kind": kind, "payload": payload}
        )
        assert r.status_code in (400, 422), (kind, r.json())
    match = paid_match(owner_client, bank, ob, "1800.00")
    first = occs(owner_client, ob["id"])[0]
    upd = call(
        owner_client,
        "post",
        "/connector/pending-changes",
        {
            "kind": "update_obligation",
            "payload": {
                "obligation_id": ob["id"],
                "payee_label": "Broadband Plus",
                "new_terms": terms(folks, amount=money("950.00"), anchor_date="2027-01-05"),
            },
        },
    ).json()
    done = call(owner_client, "post", f"/connector/pending-changes/{upd['id']}/confirm")
    assert done.status_code == 200, done.json()
    assert (
        call(owner_client, "get", f"/obligations/{ob['id']}").json()["payee_label"]
        == "Broadband Plus"
    )
    cov = call(
        owner_client,
        "post",
        "/connector/pending-changes",
        {
            "kind": "create_coverage",
            "payload": {
                "obligation_id": ob["id"],
                "match_id": match["id"],
                "first_occurrence_id": first["id"],
                "periods_covered": 2,
            },
        },
    ).json()
    assert (
        call(owner_client, "post", f"/connector/pending-changes/{cov['id']}/confirm").status_code
        == 200
    )
    assert (
        call(owner_client, "post", f"/connector/pending-changes/{uuid.uuid4()}/confirm").status_code
        == 404
    )

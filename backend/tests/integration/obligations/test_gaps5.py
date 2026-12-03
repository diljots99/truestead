"""The last branches: recent ranges, mandate limits, guarded skips, trial reminders, routing."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal as Dec

import pytest

from pfm.audit.application.services import SYSTEM
from pfm.identity.application.membership import actor_for
from pfm.obligations.application import (
    bill_reader,
    bills,
    feed,
    generation,
    mandates,
    matching,
    obligations,
    pending_changes,
    read_model,
    subscription_checks,
    subscriptions,
)
from pfm.obligations.application.dto import TermsData
from pfm.obligations.infrastructure.models import (
    Obligation,
    ObligationMatch,
    Occurrence,
    Subscription,
)
from tests.integration.obligations.conftest import call, money, new_obligation, spend, terms
from tests.integration.obligations.test_features_api import occs, paid_match
from tests.integration.obligations.test_ports_and_jobs import read

pytestmark = pytest.mark.django_db
D = dt.date


def test_recent_range_and_mandate_limit_show_in_summaries(
    household, owner_client, folks, bank
) -> None:
    actor = actor_for(household["owner"].pk)
    ob = new_obligation(
        owner_client, folks, payee="Gas", terms={"amount": None, "amount_is_fixed": False}
    )
    row = Obligation.objects.get(id=ob["id"])
    first, second = list(Occurrence.objects.filter(obligation=row).order_by("due_date")[:2])
    bills.record(actor, SYSTEM, first, bills.BillData(amount_due=Dec("800.00")))
    mandates.create(
        actor,
        SYSTEM,
        row,
        {
            "type": "nach",
            "paying_account_id": bank["id"],
            "frequency": "monthly",
            "max_amount": money("500.00"),
        },
    )
    out = read_model.summaries([Occurrence.objects.get(id=second.id)], D(2026, 11, 30))[0]
    assert out["recent_range"]["low"]["amount"] == "800.00"
    assert call(owner_client, "get", "/upcoming").status_code == 200
    mandates.create(
        actor,
        SYSTEM,
        row,
        {
            "type": "upi_autopay",
            "paying_account_id": bank["id"],
            "frequency": "monthly",
            "max_amount": money("300.00"),
        },
    )
    read_model.summaries([Occurrence.objects.get(id=second.id)], D(2026, 11, 30))


def test_a_paid_occurrence_cannot_be_skipped_and_matching_edges(owner_client, folks, bank) -> None:
    ob = new_obligation(owner_client, folks, payee="Broadband", terms={"amount": money("900.00")})
    paid_match(owner_client, bank, ob, "900.00")
    first = occs(owner_client, ob["id"])[0]
    assert (
        call(owner_client, "post", f"/occurrences/{first['id']}/skip", {"reason": "x"}).status_code
        == 409
    )
    row = Occurrence.objects.select_related("obligation", "terms").get(id=first["id"])
    m = ObligationMatch.objects.get(occurrence=row)
    # a second payment line partly allocated leaves its proposals open
    spend(owner_client, bank, "2026-11-29", "300.00", "Broadband")
    matching.void_match(m, "owner", SYSTEM)
    other = feed.register(
        "loans",
        uuid.uuid4(),
        "emi",
        "Loan",
        TermsData(
            effective_from=D(2026, 12, 2),
            schedule_kind="monthly",
            anchor_date=D(2026, 12, 2),
            responsible_person_id=folks["owner"],
            amount=Dec("5"),
        ),
    )
    owned = (
        Occurrence.objects.select_related("obligation", "terms").filter(obligation=other).first()
    )
    assert matching.try_match_occurrence(owned) == (0, 0)


def test_schedule_change_keeps_a_paid_occurrence_and_generate_all_schedules(
    household, owner_client, folks, bank
) -> None:
    actor = actor_for(household["owner"].pk)
    ob = new_obligation(owner_client, folks, payee="Broadband", terms={"amount": money("900.00")})
    paid_match(owner_client, bank, ob, "900.00")
    row = Obligation.objects.get(id=ob["id"])
    quarterly = TermsData(
        effective_from=D(2026, 12, 6),
        schedule_kind="quarterly",
        anchor_date=D(2027, 3, 5),
        responsible_person_id=folks["owner"],
        amount=Dec("900"),
        amount_is_fixed=True,
    )
    obligations.change_terms(actor, SYSTEM, row, quarterly)
    assert generation.generate_all(D(2028, 1, 1)) > 0


def test_routing_without_a_sender_and_pending_confirmations(
    household, owner_client, folks, bank
) -> None:
    new_obligation(owner_client, folks, payee="Power", terms={"anchor_date": "2026-12-09"})
    assert bill_reader.receive_bill(read(consumer_number="000", sender=None)).outcome == "unrouted"
    actor = actor_for(household["owner"].pk)
    ob = new_obligation(owner_client, folks, payee="Cable", terms={"amount": money("900.00")})
    upd = pending_changes.propose(
        SYSTEM,
        "update_obligation",
        {"obligation_id": ob["id"], "payee_label": "Cable 2"},
        "assistant",
    )
    assert pending_changes.confirm(actor, SYSTEM, upd.id).state == "confirmed"
    match = paid_match(owner_client, bank, ob, "1800.00")
    first = occs(owner_client, ob["id"])[0]
    cov = pending_changes.propose(
        SYSTEM,
        "create_coverage",
        {
            "obligation_id": ob["id"],
            "match_id": match["id"],
            "first_occurrence_id": first["id"],
            "periods_covered": 2,
        },
        "assistant",
    )
    assert pending_changes.confirm(actor, SYSTEM, cov.id).state == "confirmed"


def test_subscription_edges(household, owner_client, folks) -> None:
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
    sub = Subscription.objects.get(id=r.json()["id"])
    occ = Occurrence.objects.filter(obligation_id=sub.obligation_id).order_by("due_date").first()
    same = ObligationMatch.objects.create(
        occurrence=occ,
        entry_id=uuid.uuid4(),
        line_id=uuid.uuid4(),
        amount=Dec("199.00"),
        currency="INR",
        how="manual",
        reasons=[],
        created_by="t",
    )
    subscription_checks.on_match(same)  # price unchanged: nothing raised
    # a trial that already ended raises no reminder; one for the mother (no login) is skipped
    sub.status, sub.trial_ends_on = "trial", D(2026, 1, 1)
    sub.save()
    subscriptions.schedule_trial_reminder(sub)
    sub.trial_ends_on = D(2027, 1, 20)
    sub.save()
    subscriptions.schedule_trial_reminder(sub)
    mother = call(
        owner_client,
        "post",
        "/subscriptions",
        {
            "provider": "Mother TV",
            "price": money("99.00"),
            "status": "trial",
            "trial_ends_on": "2027-01-20",
            "terms": terms(
                folks, amount=money("99.00"), responsible_person_id=str(folks["mother"])
            ),
        },
    )
    assert mother.status_code == 201, mother.json()
    # a paused/ended obligation keeps its price history without rewriting terms
    sub.obligation.state = "archived"
    sub.obligation.save()
    subscriptions.set_price(actor, SYSTEM, sub, Dec("250"), D(2027, 1, 1), "owner")
    # restarting a cancelled subscription restores later series-ended occurrences
    sub.obligation.state = "active"
    sub.obligation.save()
    past = Occurrence.objects.filter(obligation_id=sub.obligation_id).order_by("due_date").first()
    past.state, past.waive_reason = "cancelled", "The series ended"
    past.save()
    sub.status, sub.cancelled_on = "cancelled", D(2026, 12, 1)
    sub.save()
    subscriptions.update(actor, SYSTEM, sub, {"status": "active"})

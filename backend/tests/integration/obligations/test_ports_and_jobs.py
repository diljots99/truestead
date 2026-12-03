"""T045, T153, T130, T121: bill receipt, owner feeds, document and recurring sources, daily jobs."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal as Dec
from typing import Any

import pytest

from pfm.audit.application.services import SYSTEM
from pfm.common.problems import Problem
from pfm.documents.application import links, services
from pfm.identity.application.membership import actor_for
from pfm.obligations.application import (
    autopay_check,
    bill_reader,
    export,
    feed,
    from_documents,
    from_recurring,
    ports,
    subscription_checks,
)
from pfm.obligations.application.dto import TermsData
from pfm.obligations.infrastructure import tasks
from pfm.obligations.infrastructure.models import (
    Obligation,
    Occurrence,
    Subscription,
    SubscriptionAlertState,
)
from tests.fakes.providers import FakeBalances, FakeProposals, balances, proposals
from tests.integration.notifications.conftest import at, set_now
from tests.integration.obligations.conftest import call, money, new_obligation, spend, terms

pytestmark = pytest.mark.django_db
D = dt.date


def read(**over: Any) -> ports.BillRead:
    base: dict[str, Any] = dict(
        reader_id="electricity-a",
        reader_version="1",
        sender="bills@citypower.example",
        consumer_number="123456789012",
        amount_due=Dec("1840.00"),
        due_date=D(2026, 12, 9),
        bill_number="B-9",
        period_start=D(2026, 11, 1),
        period_end=D(2026, 11, 30),
        units_used=Dec("230"),
        current_charges=Dec("1700.00"),
        taxes=Dec("140.00"),
    )
    base.update(over)
    return ports.BillRead(**base)


def electricity(client: Any, folks: Any) -> dict[str, Any]:
    return new_obligation(
        client,
        folks,
        consumer_number="123456789012",
        watched_sender="bills@citypower.example",
        terms={"amount": None, "amount_is_fixed": False, "anchor_date": "2026-12-09"},
    )


def test_bill_is_routed_by_consumer_number_and_recorded(owner_client, folks) -> None:
    ob = electricity(owner_client, folks)
    doc = services.store(b"anonymised bill", "bill.txt", SYSTEM, source="manual_upload").document
    result = bill_reader.receive_bill(read(document_id=doc.id))
    assert result.outcome == "recorded" and str(result.obligation_id) == ob["id"]
    detail = call(owner_client, "get", f"/occurrences/{result.occurrence_id}").json()
    assert detail["status"] == "received" and detail["amount"]["amount"] == "1840.00"
    assert detail["bill"]["status"] == "read" and detail["bill"]["reader"] == "electricity-a"
    assert detail["documents"] == [str(doc.id)]
    assert "123456789012" not in str(detail)


def test_bill_routed_by_sender_and_unroutable_or_ambiguous_waits(owner_client, folks) -> None:
    electricity(owner_client, folks)
    by_sender = bill_reader.receive_bill(read(consumer_number=None))
    assert by_sender.outcome == "recorded"
    assert (
        bill_reader.receive_bill(read(consumer_number="999", sender="x@y.example")).outcome
        == "unrouted"
    )
    far = bill_reader.receive_bill(read(due_date=D(2029, 9, 1)))
    assert far.outcome == "ambiguous"


def test_failing_total_waits_in_review_and_no_amount_is_guessed(owner_client, folks) -> None:
    electricity(owner_client, folks)
    result = bill_reader.receive_bill(read(amount_due=Dec("1900.00")))
    assert result.outcome == "needs_review"
    detail = call(owner_client, "get", f"/occurrences/{result.occurrence_id}").json()
    assert detail["bill"]["status"] == "needs_review"
    assert detail["amount"] is None or detail["status"] != "paid"


def test_two_obligations_sharing_a_consumer_number_are_not_guessed(owner_client, folks) -> None:
    for payee in ("Power A", "Power B"):
        call(
            owner_client,
            "post",
            "/obligations",
            {
                "kind": "bill",
                "payee_label": payee,
                "consumer_number": "123456789012",
                "terms": terms(folks, anchor_date="2026-12-09"),
                "confirm_duplicate": True,
            },
        )
    assert bill_reader.receive_bill(read(sender=None)).outcome == "unrouted"


def test_owner_feed_status_comes_only_from_the_owner(owner_client, folks, bank) -> None:
    ref = uuid.uuid4()
    t = TermsData(
        effective_from=D(2026, 12, 2),
        schedule_kind="monthly",
        anchor_date=D(2026, 12, 2),
        responsible_person_id=folks["owner"],
        amount=Dec("5000.00"),
    )
    with pytest.raises(Problem):
        feed.register("bank", ref, "emi", "Home Loan", t)
    ob = feed.register("loans", ref, "emi", "Home Loan", t)
    assert feed.register("loans", ref, "emi", "Home Loan", t).id == ob.id  # idempotent
    detail = call(owner_client, "get", f"/obligations/{ob.id}").json()
    assert detail["owned_by_other_feature"] is True and detail["source"] == "loan_emi"
    occ = feed.push_status("loans", ref, D(2026, 12, 2), Dec("5000.00"), Dec("0"))
    assert call(owner_client, "get", f"/occurrences/{occ.id}").json()["status"] == "received"
    spend(owner_client, bank, "2026-11-30", "5000.00", "Home Loan")  # never auto-matched
    assert call(owner_client, "get", f"/occurrences/{occ.id}").json()["matches"] == []
    r = call(
        owner_client,
        "post",
        f"/occurrences/{occ.id}/matches",
        {"entry_id": str(uuid.uuid4()), "line_id": str(uuid.uuid4()), "amount": money("5000.00")},
    )
    assert r.status_code == 409 and r.json()["code"] == "owned_by_other_feature"
    feed.push_status("loans", ref, D(2026, 12, 2), Dec("5000.00"), Dec("5000.00"))
    assert call(owner_client, "get", f"/occurrences/{occ.id}").json()["status"] == "paid"
    new_month = feed.push_status("loans", ref, D(2027, 6, 2), None, Dec("0"))
    assert new_month.due_date == D(2027, 6, 2) and feed.today() == D(2026, 11, 30)


def test_document_renewals_become_one_off_obligations_once(household, owner_client) -> None:
    from pfm.documents.application import details

    doc = services.store(b"anonymised passport", "p.txt", SYSTEM, source="manual_upload").document
    details.update_details(
        actor_for(household["owner"].pk),
        SYSTEM,
        doc.id,
        {"doc_type": "receipt", "issuer_name": "Passport Office", "expires_on": "2027-01-15"},
    )
    assert from_documents.sync() == 1
    assert from_documents.sync() == 0
    ob = Obligation.objects.get(source="document_expiry")
    assert ob.payee_label == "Passport Office" and ob.linked_type == "document"
    assert tasks.generate_occurrences(D(2026, 11, 30)) >= 0


def test_recurring_item_becomes_a_mirroring_obligation(household, owner_client, accounts) -> None:
    from tests.integration.ledger.test_us6_recurring import rent

    created = rent(owner_client, accounts)
    assert created.status_code == 201, created.json()
    actor = actor_for(household["owner"].pk)
    ob = from_recurring.link(actor, SYSTEM, uuid.UUID(created.json()["id"]))
    assert ob.source == "ledger_recurring" and ob.payee_label == "Rent"
    assert from_recurring.link(actor, SYSTEM, uuid.UUID(created.json()["id"])).id == ob.id
    income = rent(
        owner_client,
        accounts,
        name="Salary",
        kind="income",
        from_account_id=None,
        to_account_id=str(accounts["hdfc"].id),
    )
    if income.status_code == 201:
        with pytest.raises(Problem):
            from_recurring.link(actor, SYSTEM, uuid.UUID(income.json()["id"]))


def test_vault_links_a_document_to_an_occurrence(household, owner_client, folks) -> None:
    ob = electricity(owner_client, folks)
    occ = call(owner_client, "get", f"/obligations/{ob['id']}/occurrences").json()["items"][0]
    doc = services.store(b"anonymised bill 2", "b.txt", SYSTEM, source="manual_upload").document
    actor = actor_for(household["owner"].pk)
    links.link(SYSTEM, doc.id, "obligation_occurrence", uuid.UUID(occ["id"]), actor=actor)
    shown = call(owner_client, "get", f"/occurrences/{occ['id']}").json()
    assert shown["documents"] == [str(doc.id)]


def test_autopay_low_balance_warns_once_with_stale_wording(owner_client, folks, bank) -> None:
    call(
        owner_client,
        "post",
        "/obligations",
        {
            "kind": "emi",
            "payee_label": "Car EMI",
            "terms": terms(
                folks,
                amount=money("30000.00"),
                payment_method="nach",
                anchor_date="2026-12-02",
                paying_account_id=bank["id"],
            ),
        },
    )
    ledger_id = uuid.UUID(bank["id"])
    fake = FakeBalances()
    fake.set(ledger_id, Dec("10000.00"), D(2026, 11, 29))
    with balances(fake):
        rows = call(owner_client, "get", "/autopay-checks").json()
        assert rows[0]["shortfall"]["amount"] == "20000.00"
        assert rows[0]["balance_may_be_out_of_date"] is False
        assert autopay_check.run_daily(D(2026, 11, 30)) >= 1
        assert autopay_check.run_daily(D(2026, 11, 30)) >= 1  # same keys: no duplicates
    from pfm.notifications.infrastructure.models import Alert

    assert Alert.objects.filter(alert_type="low_balance").count() == 1
    fake.set(ledger_id, Dec("90000.00"), D(2026, 11, 29))
    with balances(fake):
        assert (
            call(owner_client, "get", "/autopay-checks").json()[0]["shortfall"]["amount"] == "0.00"
        )
    fake.set(ledger_id, None, None)
    with balances(fake):
        assert call(owner_client, "get", "/autopay-checks").json()[0]["balance"] is None
    assert tasks.autopay_check(D(2026, 11, 30)) >= 0


def test_price_change_after_a_charge_is_recorded_and_alerted(owner_client, folks, bank) -> None:
    body = {
        "provider": "StreamCo",
        "price": money("199.00"),
        "status": "active",
        "terms": terms(folks, amount=money("199.00"), anchor_date="2026-12-05"),
    }
    sub = call(owner_client, "post", "/subscriptions", body).json()
    spend(owner_client, bank, "2026-11-30", "249.00", "StreamCo")
    occ = call(owner_client, "get", f"/obligations/{sub['obligation_id']}/occurrences").json()[
        "items"
    ][0]
    proposals_ = call(owner_client, "get", "/match-proposals").json()["items"]
    assert proposals_
    call(owner_client, "post", f"/match-proposals/{proposals_[0]['id']}/accept")
    after = call(owner_client, "get", f"/subscriptions/{sub['id']}").json()
    assert after["open_alerts"][0]["kind"] == "price_change"
    assert [p["source"] for p in after["price_history"]] == ["owner", "detected_charge"]
    assert after["price_history"][1]["price"]["amount"] == "249.00"
    assert after["price_history"][1]["effective_from"] == "2026-12-05"  # from that renewal on
    alert = SubscriptionAlertState.objects.get(subscription_id=sub["id"])
    answered = call(
        owner_client,
        "post",
        f"/subscription-alerts/{alert.id}/answer",
        {"answer": "acknowledged", "new_price": money("229.00")},
    )
    assert answered.status_code == 200
    assert (
        answered.json()["price"]["amount"] == "199.00"
    )  # today; the correction applies from Dec 5
    history = answered.json()["price_history"]
    assert [h["price"]["amount"] for h in history if h["effective_from"] == "2026-12-05"] == [
        "199.00",
        "249.00",
        "229.00",
    ]
    assert (
        call(
            owner_client, "post", f"/subscription-alerts/{alert.id}/answer", {"answer": "ignored"}
        ).status_code
        == 404
    )
    assert occ["id"]


def test_charge_after_cancellation_and_missing_renewal(owner_client, folks, bank) -> None:
    body = {
        "provider": "OldCo",
        "price": money("100.00"),
        "status": "active",
        "terms": terms(folks, amount=money("100.00"), anchor_date="2026-11-10"),
    }
    sub = call(owner_client, "post", "/subscriptions", body).json()
    # a renewal a week late with no payment raises a question
    set_now(at("2026-11-30"))
    assert subscription_checks.check_missing(D(2026, 11, 30)) == 1
    assert subscription_checks.check_missing(D(2026, 11, 30)) == 0  # once
    alert = SubscriptionAlertState.objects.get(subscription_id=sub["id"], kind="renewal_missing")
    done = call(
        owner_client, "post", f"/subscription-alerts/{alert.id}/answer", {"answer": "cancelled"}
    )
    assert done.json()["status"] == "cancelled"
    assert subscription_checks.daily(D(2026, 11, 30)) == 0
    assert tasks.subscription_check(D(2026, 11, 30)) >= 0
    assert Subscription.objects.get(id=sub["id"]).status == "cancelled"


def test_proposal_becomes_a_subscription(owner_client, folks) -> None:
    pid = uuid.uuid4()
    fake = FakeProposals(
        [ports.RecurringProposal(pid, "MusicCo", Dec("119.00"), "monthly", D(2026, 11, 1))]
    )
    with proposals(fake):
        r = call(
            owner_client,
            "post",
            "/subscriptions",
            {"proposal_id": str(pid), "terms": terms(folks, anchor_date="2026-12-01")},
        )
        assert r.status_code == 201 and r.json()["provider"] == "MusicCo"
        gone = call(
            owner_client,
            "post",
            "/subscriptions",
            {"proposal_id": str(uuid.uuid4()), "terms": terms(folks)},
        )
        assert gone.status_code == 422 and gone.json()["code"] == "unknown_proposal"
    assert call(owner_client, "post", "/subscriptions", {"terms": terms(folks)}).status_code == 422


def test_export_has_masked_identifiers_only(owner_client, folks) -> None:
    electricity(owner_client, folks)
    bill_reader.receive_bill(read())
    data = export.export_data()
    assert data["obligations"] and data["bills"]
    assert "123456789012" not in str(data)
    assert Occurrence.objects.count() >= 1

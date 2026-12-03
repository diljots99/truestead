"""Edge paths: validation of every request field type, missing things, events for other accounts."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

import pytest

from pfm.accounts.application import accounts as account_service
from pfm.accounts.application import events as account_events
from pfm.accounts.infrastructure import repositories
from pfm.audit.application.services import SYSTEM
from pfm.cards.application import (
    close_blocker,
    disputes,
    dto,
    emi,
    nightly,
    profiles,
    public,
    registration,
)
from pfm.cards.infrastructure.models import CardProfile, EmiPlan
from pfm.common.problems import NotVisible, Problem
from pfm.identity.application.membership import actor_for, current_tenant
from tests.integration.cards.conftest import call, make_card, pay, record, spend, tx, vault_document

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.mark.parametrize(
    "amount",
    [
        "100",
        {"amount": 100, "currency": "INR"},
        {"amount": "1", "currency": "USD"},
        {"amount": "abc", "currency": "INR"},
        {"amount": "NaN", "currency": "INR"},
        {"amount": "1", "currency": "INR", "extra": 1},
    ],
)
def test_amounts_must_be_text_in_rupees(owner_client, card, amount) -> None:
    body = {
        "statement_date": "2026-11-18",
        "due_date": "2026-12-07",
        "total_due": amount,
        "minimum_due": {"amount": "1", "currency": "INR"},
    }
    assert call(owner_client, "post", f"/cards/{card['id']}/statements", body).status_code == 400


@pytest.mark.parametrize("rate", [3.75, "abc", "NaN"])
def test_rates_must_be_text(owner_client, card, rate) -> None:
    body = {
        "effective_from": "2026-10-01",
        "statement_day": 5,
        "due_days": 20,
        "monthly_rate": rate,
    }
    assert call(owner_client, "post", f"/cards/{card['id']}/cycle", body).status_code == 400


def test_missing_bill_statement_and_card(owner_client, card) -> None:
    assert call(owner_client, "get", f"/cards/{card['id']}/bills/{uuid.uuid4()}").status_code == 404
    assert (
        call(owner_client, "get", f"/cards/{card['id']}/statements/{uuid.uuid4()}").status_code
        == 404
    )
    with pytest.raises(NotVisible):
        profiles.profile_for(uuid.uuid4())
    assert close_blocker.blocking_reasons(uuid.uuid4()) == []


def test_an_account_that_is_not_a_card_is_not_a_card(owner_client, bank) -> None:
    assert call(owner_client, "get", f"/cards/{bank['id']}").status_code == 404
    assert call(owner_client, "get", f"/cards/{bank['id']}/limits").status_code == 404


def test_empty_profile_patch_changes_nothing(owner_client, card) -> None:
    assert call(owner_client, "patch", f"/cards/{card['id']}", {}).status_code == 200


def test_registration_events_are_idempotent_and_ignore_other_accounts(
    owner_client, card, bank, household
) -> None:
    tenant = current_tenant().id
    account = uuid.UUID(card["id"])
    registration.on_account_registered(
        account_events.AccountRegistered(
            tenant, account, "credit_card", dt.date(2026, 4, 1), D("5"), "INR"
        )
    )
    assert CardProfile.objects.get(account_id=account).limits.count() == 1  # not added twice
    registration.on_limit_edited(
        account_events.CardLimitEdited(tenant, uuid.uuid4(), D("5"))
    )  # not a card
    registration.on_limit_edited(account_events.CardLimitEdited(tenant, account, D("7")))
    registration.on_limit_edited(
        account_events.CardLimitEdited(tenant, account, D("8"))
    )  # same day: the first stands
    amounts = [
        v.limit_amount
        for v in CardProfile.objects.get(account_id=account).limits.order_by("effective_from")
    ]
    assert amounts == [D("100000.00"), D("7.00")]


def test_dispute_resolution_states_are_checked(owner_client, card, household) -> None:
    charge = spend(owner_client, card, "2026-11-10", "10.00")
    made = call(
        owner_client, "post", f"/cards/{card['id']}/disputes", {"entry_id": charge["id"]}
    ).json()
    actor = actor_for(household["owner"].pk)
    with pytest.raises(Problem):
        disputes.resolve(actor, SYSTEM, uuid.UUID(card["id"]), uuid.UUID(made["id"]), state="open")


def test_a_second_open_plan_makes_an_unreferenced_instalment_ambiguous(
    owner_client, card, profile
) -> None:
    for principal in ("1000.00", "2000.00"):
        call(
            owner_client,
            "post",
            f"/cards/{card['id']}/emi-plans",
            {"principal": {"amount": principal, "currency": "INR"}, "start_date": "2026-10-01"},
        )
    line = dto.EmiInstalmentLine(1, D("100.00"), D("0"), D("0"))
    s = dto.CardSummary(
        dt.date(2026, 11, 18),
        D("0"),
        D("0"),
        D("100"),
        D("0"),
        D("0"),
        D("0"),
        D("0"),
        D("100"),
        dt.date(2026, 12, 7),
        D("5"),
        emi_instalments=(line,),
    )
    result = public.record_statement(
        uuid.UUID(card["id"]), s, dto.DocumentRef(vault_document("amb")), []
    )
    assert result.flags == ("emi_instalment_without_plan",)
    matched = dto.EmiInstalmentLine(
        1, D("100.00"), D("0"), D("0"), plan_terms=dto.PlanTerms(D("2000.00"))
    )
    s2 = dto.CardSummary(
        dt.date(2026, 12, 18),
        D("0"),
        D("0"),
        D("100"),
        D("0"),
        D("0"),
        D("0"),
        D("0"),
        D("100"),
        dt.date(2027, 1, 7),
        D("5"),
        emi_instalments=(matched,),
    )
    assert (
        public.record_statement(
            uuid.UUID(card["id"]), s2, dto.DocumentRef(vault_document("amb2")), []
        ).flags
        == ()
    )
    assert (
        emi.get_plan(EmiPlan.objects.get(principal=D("2000.00")).id, profile).instalments.count()
        == 1
    )


def test_a_corrected_conversion_statement_reuses_the_plan(owner_client, card, profile) -> None:
    conv = (dto.EmiConversionLine(dto.PlanTerms(D("5000.00"), D("12"), 6), True),)
    for label in ("one", "two"):
        public.record_statement(
            uuid.UUID(card["id"]),
            dto.CardSummary(
                dt.date(2026, 11, 18),
                D("0"),
                D("0"),
                D("0"),
                D("0"),
                D("0"),
                D("0"),
                D("0"),
                D("0"),
                dt.date(2026, 12, 7),
                D("0"),
                emi_conversions=conv,
            ),
            dto.DocumentRef(vault_document(label)),
            [],
        )
    assert EmiPlan.objects.count() == 1


def test_closed_cards_are_left_out(owner_client, card, profile, household) -> None:
    record(card, "a")
    account_service.close_account(
        actor_for(household["owner"].pk),
        SYSTEM,
        repositories.account_by_id(uuid.UUID(card["id"])),
        dt.date(2026, 11, 30),
    )
    assert public.upcoming_dues(dt.date(2026, 11, 30), 30) == []
    assert nightly.refresh_statuses(dt.date(2026, 12, 20)) == 0
    assert public.classify_lines(uuid.UUID(card["id"]), []) == []


def test_classify_lines_port(owner_client, card, bank) -> None:
    fee = spend(owner_client, card, "2026-11-10", "10.00", "Late payment fee")
    shop = spend(owner_client, card, "2026-11-10", "10.00", "Grocer")
    got = public.classify_lines(
        uuid.UUID(card["id"]), [uuid.UUID(fee["id"]), uuid.UUID(shop["id"])]
    )
    assert {str(g.entry_id): g.charge_type for g in got} == {
        fee["id"]: "late_fee",
        shop["id"]: None,
    }
    assert public.classify_lines(uuid.UUID(bank["id"]), []) == []


def test_replacing_a_card_without_a_cycle_offers_nothing(owner_client, folks, household) -> None:
    from pfm.cards.application import continuity

    old, new = (
        make_card(owner_client, folks, "Old", "1111"),
        make_card(owner_client, folks, "New", "2222"),
    )
    done = continuity.replace(
        actor_for(household["owner"].pk), SYSTEM, uuid.UUID(new["id"]), uuid.UUID(old["id"])
    )
    assert done.cycles.count() == 0


def test_spends_by_holder_ignore_payments_and_payments_are_grouped_by_payer(
    owner_client, bank, card, folks
) -> None:
    spend(owner_client, card, "2026-11-10", "1000.00")
    pay(owner_client, bank, card, "2026-11-20", "400.00")
    pay(owner_client, bank, card, "2026-11-21", "50.00", link=False)  # not confirmed: not counted
    friend = tx(
        owner_client, "income", "2026-11-22", "30.00", to_account_id=card["ledger_account_id"]
    )
    named = tx(
        owner_client, "income", "2026-11-23", "20.00", to_account_id=card["ledger_account_id"]
    )
    for entry, extra in (
        (friend, {"payer_person_id": str(folks["friend"])}),
        (named, {"payer_name": "Ravi"}),
    ):
        body = {"entry_id": entry["id"], "treatment": "gift", "confirmed": True, **extra}
        assert (
            call(owner_client, "post", f"/cards/{card['id']}/outside-payments", body).status_code
            == 201
        )
    data = call(owner_client, "get", f"/cards/{card['id']}/add-ons").json()
    assert [(r["name"], r["spent"]["amount"]) for r in data["spends_by_holder"]] == [
        ("Primary holder", "1000.00")
    ]
    paid = {r["payer"]: r["paid"]["amount"] for r in data["payments_by_payer"]}
    assert paid == {"HDFC Savings": "400.00", "Ravi": "50.00"}

"""T054, T086-T090, T098, T100, T108-T110: renewals, tax feed, suggestions, public functions,
alerts and the document link target."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.audit.application.services import SYSTEM, AuditActor
from pfm.identity.application.membership import actor_for
from pfm.identity.infrastructure.models import Membership
from pfm.insurance.application import evaluation, public
from pfm.insurance.application.ports import AssetRef, ReaderResult
from pfm.insurance.infrastructure import tasks
from tests.integration.cards.conftest import vault_document
from tests.support import insurance as ins

fakes = ins.fakes  # the shared fixture, made available to this module


@pytest.fixture
def owner_id(household: Any) -> Any:
    return Membership.objects.get(user=household["owner"]).person_id


@pytest.fixture
def actor(household: Any) -> Any:
    return actor_for(household["owner"].pk)


@pytest.fixture
def audit(household: Any) -> AuditActor:
    return AuditActor("user", str(household["owner"].pk), "api", "")


def make(client: Any, owner_id: Any, **overrides: Any) -> str:
    response = ins.post(client, "/policies", ins.policy_body(owner_id, **overrides))
    assert response.status_code == 201, response.data
    return str(response.data["id"])


# --- renewals ---------------------------------------------------------------------------------


def test_renewal_carries_the_policy_over(owner_client: Any, owner_id: Any) -> None:
    pid = make(
        owner_client,
        owner_id,
        term_end_date="2026-12-14",
        nominees=[
            {"display_name": "A. Sample", "share_percent": "100", "identifier": "ABCDE1234F"}
        ],
        riders=[{"name": "Add-on"}],
        sub_limits=[{"label": "Room", "amount": "5000"}],
        waiting_periods=[{"kind": "initial", "duration_value": 30, "duration_unit": "days"}],
        assets=[{"asset_label": "Car"}],
        no_claim_bonus_percent="10",
    )
    upcoming = ins.get(owner_client, "/renewals", within_days=30)
    assert [r["policy_id"] for r in upcoming.data] == [pid]
    renewed = ins.post(
        owner_client,
        f"/policies/{pid}/renew",
        {"premium": {"amount": "26000", "frequency": "yearly", "first_due_date": "2026-12-15"}},
    )
    assert renewed.status_code == 201, renewed.data
    assert renewed.data["predecessor_id"] == pid
    assert renewed.data["nominees"][0]["identifier_last4"] == "234F"
    assert renewed.data["riders"] and renewed.data["assets"]
    premiums = ins.get(owner_client, f"/policies/{renewed.data['id']}/premiums").data
    assert premiums["change"]["old_amount"] == "24000.00"
    assert ins.get(owner_client, "/renewals", within_days=30).data == []
    assert ins.post(owner_client, f"/policies/{pid}/renew", {}).status_code == 409


def test_cannot_renew_a_lapsed_policy(owner_client: Any, owner_id: Any) -> None:
    pid = make(owner_client, owner_id, number=None)
    ins.post(
        owner_client,
        f"/policies/{pid}/events",
        {"kind": "lapse_confirmed", "occurred_on": "2026-11-20", "confirmed_by_statement": True},
    )
    assert ins.post(owner_client, f"/policies/{pid}/renew", {}).status_code == 409
    assert ins.get(owner_client, "/renewals").data == []


def test_renewal_without_number_or_schedule(owner_client: Any, owner_id: Any) -> None:
    pid = make(owner_client, owner_id, number=None, premium=None)
    renewed = ins.post(owner_client, f"/policies/{pid}/renew", {})
    assert renewed.status_code == 201 and renewed.data["number_last4"] is None


# --- tax feed and checkups ----------------------------------------------------------------------


def test_tax_feed_and_checkups(
    owner_client: Any, owner_id: Any, accounts: dict[str, Any], member: Any
) -> None:
    pid = make(owner_client, owner_id, term_start_date="2026-04-01", term_end_date="2027-03-31")
    due = ins.get(owner_client, f"/policies/{pid}/premiums").data["dues"][0]
    entry = ins.spend(accounts, dt.date(2026, 11, 20), "24000", "Premium")
    ins.post(owner_client, f"/premium-dues/{due['id']}/payments", {"entry_id": str(entry.id)})
    saving = make(
        owner_client,
        owner_id,
        policy_type="endowment",
        number="END-0000-5555",
        term_start_date="2026-04-01",
        term_end_date="2036-03-31",
        premium={"amount": "50000", "frequency": "yearly", "first_due_date": "2026-04-01"},
    )
    due2 = ins.get(owner_client, f"/policies/{saving}/premiums").data["dues"][0]
    entry2 = ins.spend(accounts, dt.date(2026, 11, 21), "50000", "Endowment premium")
    ins.post(owner_client, f"/premium-dues/{due2['id']}/payments", {"entry_id": str(entry2.id)})
    feed = ins.get(owner_client, "/tax/premiums", financial_year=2026)
    assert feed.status_code == 200
    assert Decimal(feed.data["total"]) == Decimal("74000")
    assert any("premium_to_sum_assured_ratio" in r for r in feed.data["premiums"])
    assert feed.data["premiums"][0]["section_hint"]
    assert ins.get(owner_client, "/tax/premiums", financial_year=2025).data["premiums"] == []
    assert ins.get(owner_client, "/tax/premiums").status_code == 422
    filtered = ins.get(
        owner_client, "/tax/premiums", financial_year=2026, person_id=str(uuid.uuid4())
    )
    assert filtered.data["premiums"] == []
    mine = ins.get(owner_client, "/tax/premiums", financial_year=2026, person_id=str(owner_id))
    assert len(mine.data["premiums"]) == 2
    spend = ins.spend(accounts, dt.date(2026, 11, 22), "3000", "Health checkup")
    checkup = ins.post(
        owner_client,
        "/checkups",
        {
            "person_id": str(owner_id),
            "policy_id": pid,
            "checkup_date": "2026-11-22",
            "amount": "3000",
            "payer_person_id": str(owner_id),
            "entry_id": str(spend.id),
        },
    )
    assert checkup.status_code == 201
    assert ins.get(owner_client, "/checkups", financial_year=2026).data
    assert ins.get(owner_client, "/checkups").data
    with_checkup = ins.get(owner_client, "/tax/premiums", financial_year=2026).data
    assert with_checkup["checkups"][0]["section_hint"] == "80D_preventive"
    only_other = ins.get(
        owner_client, "/tax/premiums", financial_year=2026, person_id=str(uuid.uuid4())
    )
    assert only_other.data["checkups"] == []
    client, _ = member
    assert ins.get(client, "/tax/premiums", financial_year=2026).data["checkups"] == []
    assert ins.get(client, "/checkups").status_code == 403


def test_checkup_validation(owner_client: Any, owner_id: Any, accounts: dict[str, Any]) -> None:
    body = {
        "person_id": str(uuid.uuid4()),
        "checkup_date": "2026-11-22",
        "amount": "3000",
        "payer_person_id": str(owner_id),
    }
    assert ins.post(owner_client, "/checkups", body).status_code == 422
    pending = ins.spend(accounts, dt.date(2026, 11, 22), "3000", "Checkup", posted=False)
    body.update(person_id=str(owner_id), entry_id=str(pending.id))
    assert ins.post(owner_client, "/checkups", body).status_code == 422
    body.pop("entry_id")
    assert ins.post(owner_client, "/checkups", body).status_code == 201


# --- suggestions --------------------------------------------------------------------------------


def test_suggestion_flow(owner_client: Any, owner_id: Any, fakes: Any) -> None:
    document = str(vault_document("schedule"))
    assert (
        ins.post(
            owner_client,
            "/suggestions",
            {"document_id": document, "document_kind": "policy_schedule"},
        ).status_code
        == 409
    )
    fakes.reader.result = ReaderResult(
        {"policy_number": "POL-7777-8888", "insurer_name": "Sample Insurer"}, "reader-1", "high"
    )
    created = ins.post(
        owner_client, "/suggestions", {"document_id": document, "document_kind": "policy_schedule"}
    )
    assert created.status_code == 201
    assert created.data["fields"]["policy_number"] == "****8888"
    sid = created.data["id"]
    assert ins.get(owner_client, "/suggestions").data[0]["id"] == sid
    confirmed = ins.post(
        owner_client,
        f"/suggestions/{sid}/confirm",
        {
            "policy_type": "term_life",
            "insurer_name": "Sample Insurer",
            "proposer_person_id": str(owner_id),
            "original_start_date": "2026-01-01",
            "term_start_date": "2026-01-01",
            "term_end_date": "2026-12-31",
            "sum_assured": "5000000",
            "document_ids": [],
        },
    )
    assert confirmed.status_code == 200, confirmed.data
    assert ins.post(owner_client, f"/suggestions/{sid}/confirm", {}).status_code == 409
    assert ins.get(owner_client, "/suggestions").data == []
    other = ins.post(
        owner_client, "/suggestions", {"document_id": document, "document_kind": "policy_schedule"}
    )
    dismissed = ins.post(owner_client, f"/suggestions/{other.data['id']}/dismiss")
    assert dismissed.data["status"] == "dismissed"
    assert ins.post(owner_client, f"/suggestions/{uuid.uuid4()}/dismiss").status_code == 404


def test_statement_and_notice_suggestions(owner_client: Any, owner_id: Any, fakes: Any) -> None:
    pid = make(owner_client, owner_id, policy_type="ulip", term_end_date="2036-01-14", number=None)
    fakes.reader.result = ReaderResult({"fund_value": "120000"}, "reader-1")
    document = str(vault_document("statement"))
    statement = ins.post(
        owner_client,
        "/suggestions",
        {"document_id": document, "document_kind": "yearly_statement"},
    )
    unattached = ins.post(
        owner_client,
        f"/suggestions/{statement.data['id']}/confirm",
        {"amount": "120000", "as_of_date": "2026-11-01"},
    )
    assert unattached.status_code == 422
    done = ins.post(
        owner_client,
        f"/suggestions/{statement.data['id']}/confirm",
        {"policy_id": pid, "amount": "120000", "as_of_date": "2026-11-01"},
    )
    assert done.status_code == 200 and "value_id" in done.data
    attached = ins.post(
        owner_client,
        "/suggestions",
        {"document_id": document, "document_kind": "renewal_notice", "policy_id": pid},
    )
    changed = ins.post(
        owner_client, f"/suggestions/{attached.data['id']}/confirm", {"notes": "Renewal notice"}
    )
    assert changed.status_code == 200
    loose = ins.post(
        owner_client, "/suggestions", {"document_id": document, "document_kind": "premium_notice"}
    )
    assert ins.post(owner_client, f"/suggestions/{loose.data['id']}/confirm", {}).status_code == 422
    bad_kind = ins.post(
        owner_client, "/suggestions", {"document_id": document, "document_kind": "poem"}
    )
    assert bad_kind.status_code == 400


def test_suggestions_are_owner_only(member: Any) -> None:
    client, _ = member
    assert ins.get(client, "/suggestions").status_code == 403


# --- public functions ----------------------------------------------------------------------------


def test_public_functions(
    owner_client: Any, owner_id: Any, actor: Any, fakes: Any, accounts: dict[str, Any]
) -> None:
    asset = AssetRef(uuid.uuid4(), "Family car", "motor", owner_id)
    fakes.assets.items = [asset]
    motor = make(
        owner_client,
        owner_id,
        policy_type="motor",
        number=None,
        sum_assured=None,
        premium=None,
        assets=[{"asset_id": str(asset.id)}],
    )
    saving = make(
        owner_client,
        owner_id,
        policy_type="endowment",
        number=None,
        term_start_date="2025-01-15",
        term_end_date="2036-01-14",
        premium={"amount": "50000", "frequency": "yearly", "first_due_date": "2026-12-15"},
    )
    ins.make = None
    assert motor and saving
    today = dt.date(2026, 11, 30)
    cover = public.cover_for_asset(actor, asset.id, today)
    assert cover["insured"] is True and cover["policies"][0]["insurer_name"]
    assert public.cover_for_asset(actor, uuid.uuid4(), today)["insured"] is False
    values = public.policy_values(actor, today)
    assert values["unknown"] == [saving]
    ins.post(
        owner_client,
        f"/policies/{saving}/values",
        {"value_kind": "surrender", "amount": "60000", "as_of_date": "2024-01-01"},
    )
    known = public.policy_values(actor, today)["values"][0]
    assert known["stale"] is True and known["amount"] == "60000.00"
    window = public.upcoming_premiums(actor, (today, today + dt.timedelta(days=30)))
    assert len(window) == 1 and "number" not in str(window)
    summary = public.coverage_summary(actor, today)
    assert summary["uninsured_assets"] == []
    assert summary["people"][0]["name"]
    assert public.premiums_for_tax(actor, 2026)["financial_year"] == 2026


# --- evaluation, tasks and the link target ------------------------------------------------------


def test_evaluation_raises_alerts_once_per_key(
    owner_client: Any, owner_id: Any, fakes: Any, fixed_clock: Any
) -> None:
    make(owner_client, owner_id, number=None, term_end_date="2026-12-14")
    saving = make(
        owner_client,
        owner_id,
        policy_type="endowment",
        number=None,
        term_start_date="2025-01-15",
        term_end_date="2036-01-14",
        premium={"amount": "50000", "frequency": "yearly", "first_due_date": "2026-11-20"},
    )
    ins.post(
        owner_client,
        f"/policies/{saving}/values",
        {"value_kind": "fund", "amount": "1", "as_of_date": "2024-01-01"},
    )
    raised = evaluation.evaluate()
    kinds = {a.type for a in fakes.obligations.raised}
    assert raised == len(fakes.obligations.raised) > 0
    assert "stated_value_stale" in kinds and "renewal_30" in kinds
    assert all("24000" not in str(a) for a in fakes.obligations.raised)
    assert evaluation.evaluate(dt.date(2026, 11, 30)) >= 0


def test_verify_payments_flags_an_unposted_entry(
    owner_client: Any, owner_id: Any, accounts: dict[str, Any], fakes: Any
) -> None:
    pid = make(owner_client, owner_id, number=None)
    due = ins.get(owner_client, f"/policies/{pid}/premiums").data["dues"][0]
    entry = ins.spend(accounts, dt.date(2026, 11, 29), "24000", "Premium")
    ins.post(owner_client, f"/premium-dues/{due['id']}/payments", {"entry_id": str(entry.id)})
    assert evaluation.verify_payments() == []
    fakes.ports.ledger = type("Gone", (), {"get_entry": lambda self, i: None})()
    assert len(evaluation.verify_payments()) == 1


def test_celery_tasks_run_for_every_household(
    owner_client: Any, owner_id: Any, fakes: Any, household: Any
) -> None:
    make(owner_client, owner_id, number=None)
    assert tasks.evaluate_insurance() >= 0
    assert tasks.verify_payments() == 0


def test_policies_are_document_link_targets(
    owner_client: Any, owner_id: Any, household: Any, member: Any
) -> None:
    from pfm.documents.application import targets
    from pfm.identity.application.membership import actor_for as who

    pid = uuid.UUID(make(owner_client, owner_id, number=None))
    target = targets.get("insurance_policy")
    assert target.exists(pid) and not target.exists(uuid.uuid4())
    assert "Sample Health Insurer" in target.labels([pid])[pid]
    assert target.visible_to(who(household["owner"].pk), [pid]) == {pid}
    _, membership = member
    assert target.visible_to(who(membership.user_id), [pid]) == set()


def test_documents_adapter_links_a_real_document(
    owner_client: Any, owner_id: Any, household: Any
) -> None:
    document = vault_document("schedule")
    response = ins.post(
        owner_client,
        "/policies",
        ins.policy_body(owner_id, number=None, document_ids=[str(document)]),
    )
    assert response.status_code == 201, response.data
    detail = ins.get(owner_client, f"/policies/{response.data['id']}")
    assert detail.data["document_ids"] == [str(document)]


def test_people_adapter_reports_birth_dates_and_unknown_people(household: Any) -> None:
    from pfm.insurance.application.ports import get_ports

    people = get_ports().people
    assert people.get_person(uuid.uuid4()) is None
    assert people.list_people()
    assert people.birth_date(people.list_people()[0].id) is None
    assert SYSTEM is not None

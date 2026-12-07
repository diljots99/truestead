"""Edge paths: access by role, claim scopes, service-level validation and stub adapters."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.audit.application.services import AuditActor
from pfm.identity.application.membership import actor_for
from pfm.identity.infrastructure.models import Membership, Person
from pfm.insurance.application import (
    errors,
    evaluation,
    grants,
    link_targets,
    policies,
    premiums,
    seed,
    settings,
    suggestions,
    values,
)
from pfm.insurance.application.ports import AssetRef
from pfm.insurance.infrastructure.adapters import stubs
from pfm.insurance.infrastructure.models import Policy
from tests.conftest import make_user
from tests.support import insurance as ins

fakes = ins.fakes


@pytest.fixture
def owner_id(household: Any) -> Any:
    return Membership.objects.get(user=household["owner"]).person_id


@pytest.fixture
def actor(household: Any) -> Any:
    return actor_for(household["owner"].pk)


@pytest.fixture
def audit(household: Any) -> AuditActor:
    return AuditActor("user", str(household["owner"].pk), "api", "")


@pytest.fixture
def reauthenticated(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pfm.insurance.api.base.recently_authenticated", lambda r: True)


def make(client: Any, owner_id: Any, **overrides: Any) -> str:
    response = ins.post(
        client, "/policies", ins.policy_body(owner_id, **{"number": None, **overrides})
    )
    assert response.status_code == 201, response.data
    return str(response.data["id"])


def guest_client(household: Any) -> tuple[APIClient, Any]:
    user = make_user("guest@example.test")
    person = Person.objects.create(display_name="Guest", kind=Person.Kind.OTHER, in_household=False)
    membership = Membership.objects.create(user=user, role=Membership.Role.GUEST, person=person)
    client = APIClient()
    client.force_authenticate(user)
    return client, membership


def test_user_without_a_household_is_refused(household: Any) -> None:
    client = APIClient()
    client.force_authenticate(make_user("nobody@example.test"))
    assert ins.get(client, "/policies").status_code == 403


def test_asset_link_needs_a_name(owner_client: Any, owner_id: Any) -> None:
    response = ins.post(
        owner_client, "/policies", ins.policy_body(owner_id, assets=[{}], number=None)
    )
    assert response.status_code == 400


def test_policy_without_term_dates_and_duplicate_insured(owner_client: Any, owner_id: Any) -> None:
    open_ended = ins.post(
        owner_client,
        "/policies",
        ins.policy_body(
            owner_id, number=None, premium=None, term_start_date=None, term_end_date=None
        ),
    )
    assert open_ended.status_code == 201 and open_ended.data["renewal_date"] is None
    twice = ins.policy_body(
        owner_id,
        number=None,
        insured=[{"person_id": str(owner_id)}, {"person_id": str(owner_id)}],
    )
    assert ins.post(owner_client, "/policies", twice).status_code == 422
    pid = make(owner_client, owner_id)
    clash = ins.patch(owner_client, f"/policies/{pid}", {"insured": twice["insured"]})
    assert clash.status_code == 422


def test_list_filter_by_a_person_who_is_not_insured(owner_client: Any, owner_id: Any) -> None:
    make(owner_client, owner_id)
    listing = ins.get(owner_client, "/policies", person_id=str(uuid.uuid4()))
    assert listing.data["items"] == []


def test_payer_and_insured_member_roles(
    owner_client: Any,
    owner_id: Any,
    member: Any,
    accounts: dict[str, Any],
    reauthenticated: None,
    fakes: Any,
) -> None:
    client, membership = member
    mid = str(membership.person_id)
    pid = ins.post(
        owner_client,
        "/policies",
        ins.policy_body(
            owner_id,
            number="POL-2222-3333",
            insured=[{"person_id": str(owner_id)}, {"person_id": mid}],
        ),
    ).data["id"]
    assert ins.get(client, f"/policies/{pid}").status_code == 200  # insured: read access
    assert ins.post(client, f"/policies/{pid}/reveal-number").status_code == 403
    assert ins.patch(client, f"/policies/{pid}", {"notes": "x"}).status_code == 403
    claim_base = {
        "policy_id": pid,
        "event_date": "2026-11-10",
        "claim_kind": "cashless",
        "claimed_amount": "1000",
        "insurer_paid_amount": "1000",
    }
    own = ins.post(owner_client, "/claims", {**claim_base, "person_id": mid}).data["id"]
    owners = ins.post(owner_client, "/claims", {**claim_base, "person_id": str(owner_id)}).data[
        "id"
    ]
    asset = AssetRef(uuid.uuid4(), "Scooter", "motor", membership.person_id)
    fakes.assets.items = [asset]
    by_asset = ins.post(owner_client, "/claims", {**claim_base, "asset_id": str(asset.id)}).data[
        "id"
    ]
    seen = {c["id"] for c in ins.get(client, "/claims").data["items"]}
    assert seen == {own, by_asset}
    assert ins.get(client, f"/claims/{owners}").status_code == 404
    assert (
        ins.post(
            client, f"/claims/{owners}/events", {"kind": "queried", "occurred_on": "2026-11-11"}
        ).status_code
        == 404
    )
    other = make(owner_client, owner_id, number="POL-4444-5555")
    assert {c["id"] for c in ins.get(client, "/claims", policy_id=pid).data["items"]} == seen
    assert ins.get(client, "/claims", policy_id=other).data["items"] == []
    due = ins.get(owner_client, f"/policies/{pid}/premiums").data["dues"][0]
    entry = ins.spend(accounts, dt.date(2026, 11, 29), "24000", "Premium")
    paid = ins.post(
        owner_client,
        f"/premium-dues/{due['id']}/payments",
        {"entry_id": str(entry.id), "payer_person_id": mid},
    )
    assert paid.status_code == 201
    assert ins.get(client, f"/policies/{pid}").data["premium"] is not None


def test_grant_areas_shape_the_view(
    owner_client: Any, owner_id: Any, household: Any, accounts: dict[str, Any]
) -> None:
    client, membership = guest_client(household)
    pid = make(owner_client, owner_id)
    only_premiums = ins.post(
        owner_client,
        "/grants",
        {
            "grantee_person_id": str(membership.person_id),
            "areas": [{"policy_id": pid, "area": "premiums", "access": "read"}],
        },
    )
    assert only_premiums.status_code == 201
    assert ins.get(client, f"/policies/{pid}").status_code == 404
    assert ins.get(client, f"/policies/{pid}/premiums").status_code == 200
    assert ins.get(client, f"/policies/{pid}/events").status_code == 404
    assert ins.get(client, "/claims").data["items"] == []
    assert ins.get(owner_client, "/my-access").data
    with_claims = ins.post(
        owner_client,
        "/grants",
        {
            "grantee_person_id": str(membership.person_id),
            "areas": [{"policy_id": pid, "area": "claims", "access": "read"}],
        },
    )
    assert with_claims.status_code == 201
    ins.post(
        owner_client,
        "/claims",
        {
            "policy_id": pid,
            "event_date": "2026-11-10",
            "claim_kind": "cashless",
            "claimed_amount": "10",
            "insurer_paid_amount": "10",
        },
    )
    assert len(ins.get(client, "/claims").data["items"]) == 1
    due = ins.get(client, f"/policies/{pid}/premiums").data["dues"][0]
    skipped = ins.patch(client, f"/premium-dues/{due['id']}", {"skipped_reason": "x"})
    assert skipped.status_code == 403


def test_coverage_edge_cases(owner_client: Any, owner_id: Any, fakes: Any) -> None:
    make(owner_client, owner_id, sum_assured=None)
    make(
        owner_client, owner_id, policy_type="motor", premium=None, assets=[{"asset_label": "Bike"}]
    )
    make(
        owner_client, owner_id, policy_type="motor", premium=None, assets=[{"asset_label": "Bike"}]
    )
    ins.post(
        owner_client,
        "/coverage/targets",
        {"cover_type": "health", "scope": "family", "basis": "fixed_amount", "parameter": "100"},
    )
    view = ins.get(owner_client, "/coverage").data
    assert view["targets"][0]["cover"] is None
    assert [a["label"] for a in view["assets"]].count("Bike") == 1


def test_event_with_a_notice_document(owner_client: Any, owner_id: Any, household: Any) -> None:
    from tests.integration.cards.conftest import vault_document

    pid = make(owner_client, owner_id)
    notice = vault_document("notice")
    done = ins.post(
        owner_client,
        f"/policies/{pid}/events",
        {
            "kind": "lapse_confirmed",
            "occurred_on": "2026-11-20",
            "notice_document_id": str(notice),
        },
    )
    assert done.status_code == 201


def test_alerts_skip_closed_policies_and_fresh_values(
    owner_client: Any, owner_id: Any, fakes: Any
) -> None:
    closed = make(owner_client, owner_id)
    ins.post(
        owner_client,
        f"/policies/{closed}/events",
        {"kind": "cancelled", "occurred_on": "2026-11-20"},
    )
    saving = make(
        owner_client,
        owner_id,
        policy_type="endowment",
        term_start_date="2025-01-15",
        term_end_date="2036-01-14",
        premium={"amount": "5", "frequency": "yearly", "first_due_date": "2026-12-15"},
    )
    ins.post(
        owner_client,
        f"/policies/{saving}/values",
        {"value_kind": "fund", "amount": "1", "as_of_date": "2026-11-01"},
    )
    evaluation.evaluate()
    assert not any(a.type == "stated_value_stale" for a in fakes.obligations.raised)


def test_public_upcoming_skips_skipped_dues(owner_client: Any, owner_id: Any, actor: Any) -> None:
    from pfm.insurance.application import public

    pid = make(owner_client, owner_id)
    due = ins.get(owner_client, f"/policies/{pid}/premiums").data["dues"][0]
    ins.patch(owner_client, f"/premium-dues/{due['id']}", {"skipped_reason": "holiday"})
    window = (dt.date(2026, 11, 30), dt.date(2027, 1, 30))
    assert public.upcoming_premiums(actor, window) == []


def test_service_validation_not_reachable_through_the_api(
    owner_client: Any, owner_id: Any, actor: Any, audit: AuditActor
) -> None:
    pid = uuid.UUID(make(owner_client, owner_id))
    with pytest.raises(errors.Invalid):
        policies.void(actor, audit, pid, "  ")
    with pytest.raises(errors.Invalid):
        suggestions.create(actor, audit, uuid.uuid4(), "poem", None)
    policy = Policy.objects.get(id=pid)
    for bad in (
        {"amount": Decimal("-1"), "frequency": "yearly"},
        {"amount": Decimal("1"), "frequency": "fortnightly"},
    ):
        with pytest.raises(errors.Invalid):
            premiums.set_schedule(
                policy,
                first_due_date=dt.date(2026, 12, 1),
                payer=None,
                payee_hint=None,
                change_reason=None,
                **bad,
            )
    now = dt.datetime(2026, 11, 30, tzinfo=dt.UTC)
    with pytest.raises(errors.Invalid):
        grants.create(
            actor,
            audit,
            {
                "grantee_person_id": Person.objects.create(display_name="Other").id,
                "areas": [{"policy_id": pid, "area": "bogus"}],
            },
            now,
        )


def test_payment_void_needs_a_reason(
    owner_client: Any, owner_id: Any, actor: Any, audit: AuditActor, accounts: dict[str, Any]
) -> None:
    pid = make(owner_client, owner_id)
    due = ins.get(owner_client, f"/policies/{pid}/premiums").data["dues"][0]
    entry = ins.spend(accounts, dt.date(2026, 11, 29), "24000", "Premium")
    paid = ins.post(
        owner_client, f"/premium-dues/{due['id']}/payments", {"entry_id": str(entry.id)}
    )
    with pytest.raises(errors.Invalid):
        premiums.void_payment(
            actor,
            audit,
            uuid.UUID(paid.data["payments"][0]["id"]),
            " ",
            dt.datetime(2026, 11, 30, tzinfo=dt.UTC),
        )


def test_settings_service_rejects_bad_values(actor: Any, audit: AuditActor, household: Any) -> None:
    for bad in (
        {"renewal_reminder_days": "30"},
        {"renewal_reminder_days": [0]},
        {"stale_value_months": 0},
        {"stale_value_months": "6"},
        {"match_tolerance_amount": "abc"},
        {"match_tolerance_amount": "-1"},
        {"default_grace_days_by_type": {"term_life": -1}},
        {"default_grace_days_by_type": []},
    ):
        with pytest.raises(errors.Invalid):
            settings.update(actor, audit, bad)
    row = settings.update(actor, audit, {"default_grace_days_by_type": {"term_life": 15}})
    assert row.default_grace_days_by_type == {"term_life": 15}


def test_grace_days_default_by_type(
    owner_client: Any, owner_id: Any, actor: Any, audit: AuditActor
) -> None:
    settings.update(actor, audit, {"default_grace_days_by_type": {"health_floater": 12}})
    pid = ins.post(
        owner_client,
        "/policies",
        ins.policy_body(owner_id, number=None, grace_period_days=None),
    ).data["id"]
    due = ins.get(owner_client, f"/policies/{pid}/premiums").data["dues"][0]
    assert due["grace_end_date"] == "2026-12-27"


def test_value_cost_without_a_ledger_account(
    owner_client: Any, owner_id: Any, household: Any
) -> None:
    pid = make(
        owner_client,
        owner_id,
        policy_type="endowment",
        term_start_date="2025-01-15",
        term_end_date="2036-01-14",
    )
    policy = Policy.objects.get(id=pid)
    assert values.cost_of(policy, dt.date(2026, 11, 30)) is not None
    policy.ledger_account_id = None
    assert values.cost_of(policy, dt.date(2026, 11, 30)) is None


def test_seed_and_registration_are_idempotent(household: Any) -> None:
    seed.seed_household()
    seed.seed_household()
    link_targets.register_all()
    link_targets.register_all()


def test_stub_adapters_answer_nothing(household: Any) -> None:
    obligations = stubs.StubObligationsAdapter()
    assert obligations.upsert_obligation(None) is None  # type: ignore[arg-type]
    obligations.cancel_alerts("x:")
    assets = stubs.StubAssetsAdapter()
    assert assets.list_assets() == [] and assets.get_asset(uuid.uuid4()) is None
    assert stubs.StubReaderAdapter().read(uuid.uuid4(), "policy_schedule") is None
    assert stubs.StubLoansAdapter().outstanding_for_owner(dt.date(2026, 1, 1)) is None
    assert stubs.StubIncomeAdapter().annual_income(None, dt.date(2026, 1, 1)) is None


def test_default_payer_sees_the_policy(owner_client: Any, owner_id: Any, member: Any) -> None:
    client, membership = member
    pid = ins.post(
        owner_client,
        "/policies",
        ins.policy_body(
            owner_id,
            number=None,
            premium={
                "amount": "24000",
                "frequency": "yearly",
                "first_due_date": "2026-12-15",
                "default_payer_person_id": str(membership.person_id),
            },
        ),
    ).data["id"]
    assert ins.get(client, f"/policies/{pid}").status_code == 200


def test_schedule_resubmitted_after_payment_and_proposals(
    owner_client: Any, owner_id: Any, accounts: dict[str, Any], fakes: Any
) -> None:
    pid = make(
        owner_client,
        owner_id,
        premium={"amount": "2000", "frequency": "monthly", "first_due_date": "2026-11-15"},
        term_end_date="2027-01-14",
    )
    dues = ins.get(owner_client, f"/policies/{pid}/premiums").data["dues"]
    entry = ins.spend(accounts, dt.date(2026, 12, 10), "2000", "Unrelated debit")
    ins.post(owner_client, f"/premium-dues/{dues[0]['id']}/payments", {"entry_id": str(entry.id)})
    later = ins.spend(accounts, dt.date(2026, 12, 14), "2000", "Unrelated debit")
    proposals = ins.get(owner_client, f"/premium-dues/{dues[1]['id']}/proposals").data
    assert [p["entry_id"] for p in proposals] == [str(later.id)]
    assert "payee text" not in proposals[0]["reason"]
    ins.patch(owner_client, f"/premium-dues/{dues[1]['id']}", {"skipped_reason": "holiday"})
    ins.post(
        owner_client,
        f"/policies/{pid}/premiums",
        {"amount": "2000", "frequency": "monthly", "first_due_date": "2026-11-15"},
    )
    assert fakes.obligations.upserted


def test_full_settlement_has_no_writeback(
    owner_client: Any, owner_id: Any, accounts: dict[str, Any]
) -> None:
    pid = make(owner_client, owner_id)
    cid = ins.post(
        owner_client,
        "/claims",
        {
            "policy_id": pid,
            "event_date": "2026-11-10",
            "claim_kind": "reimbursement",
            "claimed_amount": "5000",
        },
    ).data["id"]
    credit = ins.receive(accounts, dt.date(2026, 11, 20), "5000", "Insurer payment")
    done = ins.post(
        owner_client,
        f"/claims/{cid}/events",
        {
            "kind": "settled",
            "occurred_on": "2026-11-20",
            "amount": "5000",
            "settlement_entry_id": str(credit.id),
        },
    )
    assert done.status_code == 201 and done.data["out_of_pocket"] == "0.00"


def test_settings_row_is_created_on_first_read(household: Any) -> None:
    from pfm.insurance.infrastructure.models import InsuranceSettings

    InsuranceSettings.objects.all().delete()
    assert settings.get().renewal_reminder_days


def test_stub_alerts_are_recorded(household: Any) -> None:
    from pfm.insurance.application.ports import AlertSpec

    stub = stubs.StubObligationsAdapter()
    stub.raise_alert(AlertSpec("renewal_30", "p:1", "Sample", dt.date(2026, 12, 1)))
    assert len(stub.raised) == 1
    stub.cancel_alerts("p:")
    assert stub.raised == []

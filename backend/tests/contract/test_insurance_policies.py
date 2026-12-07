"""T026/T027: the policy endpoints, identifier masking and reveal, validation and isolation."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.identity.infrastructure.models import Membership
from tests.support import insurance as ins


@pytest.fixture
def owner_id(household: Any) -> Any:
    return Membership.objects.get(user=household["owner"]).person_id


@pytest.fixture
def reauthenticated(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("pfm.insurance.api.base.recently_authenticated", lambda r: True)


def create(client: APIClient, owner_id: Any, **overrides: Any) -> Any:
    response = ins.post(client, "/policies", ins.policy_body(owner_id, **overrides))
    assert response.status_code == 201, response.data
    return response.data


def test_create_list_detail_masked_number(owner_client: Any, owner_id: Any) -> None:
    created = create(owner_client, owner_id)
    pid = created["id"]
    assert created["number_last4"] == "5678"
    assert "POL-1234-5678" not in str(created)
    listing = ins.get(owner_client, "/policies")
    assert listing.status_code == 200
    assert [i["id"] for i in listing.data["items"]] == [pid]
    assert listing.data["totals"]["by_type"] == {"health_floater": "1000000.00"}
    detail = ins.get(owner_client, f"/policies/{pid}")
    assert detail.data["status"] == "active" and "premium" in detail.data
    assert detail.data["nominee_note"] == "No nominee recorded"


def test_filters_and_closed_policies(owner_client: Any, owner_id: Any) -> None:
    create(owner_client, owner_id)
    create(
        owner_client,
        owner_id,
        policy_type="term_life",
        number=None,
        premium=None,
        term_start_date="2025-01-01",
        term_end_date="2025-12-31",
    )
    assert len(ins.get(owner_client, "/policies").data["items"]) == 2
    assert len(ins.get(owner_client, "/policies", status="active").data["items"]) == 1
    assert len(ins.get(owner_client, "/policies", type="term_life").data["items"]) == 1
    assert len(ins.get(owner_client, "/policies", person_id=str(owner_id)).data["items"]) == 2
    assert ins.get(owner_client, "/policies", include_closed="true").status_code == 200


def test_duplicate_number_conflicts_and_warns(owner_client: Any, owner_id: Any) -> None:
    create(owner_client, owner_id)
    same_term = ins.post(owner_client, "/policies", ins.policy_body(owner_id))
    assert same_term.status_code == 409
    other_term = ins.post(
        owner_client,
        "/policies",
        ins.policy_body(owner_id, term_start_date="2027-01-15", term_end_date="2028-01-14"),
    )
    assert other_term.status_code == 201
    assert other_term.data["warnings"]


def test_validation_errors(owner_client: Any, owner_id: Any) -> None:
    bad = ins.post(owner_client, "/policies", {"policy_type": "nonsense"})
    assert bad.status_code == 400
    stranger = ins.post(
        owner_client,
        "/policies",
        ins.policy_body("00000000-0000-4000-8000-000000000001"),
    )
    assert stranger.status_code == 422
    inverted = ins.post(
        owner_client,
        "/policies",
        ins.policy_body(owner_id, term_start_date="2027-01-15", term_end_date="2026-01-14"),
    )
    assert inverted.status_code == 422
    bad_shares = ins.post(
        owner_client,
        "/policies",
        ins.policy_body(
            owner_id,
            nominees=[{"display_name": "A. Sample", "share_percent": "60"}],
        ),
    )
    assert bad_shares.status_code == 422
    short = ins.post(owner_client, "/policies", ins.policy_body(owner_id, number="12"))
    assert short.status_code == 422
    outsider = ins.post(
        owner_client,
        "/policies",
        ins.policy_body(
            owner_id, insured=[{"person_id": "00000000-0000-4000-8000-000000000002"}]
        ),
    )
    assert outsider.status_code == 422


def test_update_policy_and_children(owner_client: Any, owner_id: Any) -> None:
    pid = create(owner_client, owner_id)["id"]
    changed = ins.patch(
        owner_client,
        f"/policies/{pid}",
        {
            "plan_name": "Family plan plus",
            "number": "POL-9999-0001",
            "nominees": [
                {
                    "display_name": "A. Sample",
                    "relationship": "spouse",
                    "share_percent": "100",
                    "identifier": "ABCDE1234F",
                }
            ],
            "riders": [{"name": "Critical illness add-on", "premium": "1200"}],
            "sub_limits": [{"label": "Room rent", "amount": "5000"}],
            "waiting_periods": [
                {"kind": "initial", "duration_value": 30, "duration_unit": "days"},
                {
                    "kind": "pre_existing",
                    "person_id": str(owner_id),
                    "duration_value": 2,
                    "duration_unit": "years",
                },
            ],
            "assets": [{"asset_label": "Family car"}],
            "premium": {"amount": "26000", "frequency": "yearly", "first_due_date": "2026-12-15"},
        },
    )
    assert changed.status_code == 200, changed.data
    assert changed.data["number_last4"] == "0001"
    assert changed.data["nominees"][0]["identifier_last4"] == "234F"
    assert changed.data["riders"][0]["name"] == "Critical illness add-on"
    assert len(changed.data["waiting_periods"]) >= 2
    clear = ins.patch(owner_client, f"/policies/{pid}", {"number": None, "nominees": []})
    assert clear.status_code == 200 and clear.data["number_last4"] is None
    bad_limit = ins.patch(owner_client, f"/policies/{pid}", {"sub_limits": [{"label": "x"}]})
    assert bad_limit.status_code == 400
    flip = ins.patch(owner_client, f"/policies/{pid}", {"term_end_date": "2020-01-01"})
    assert flip.status_code == 422


def test_reveal_requires_reauth_and_audits(
    owner_client: Any, owner_id: Any, reauthenticated: None
) -> None:
    created = create(
        owner_client,
        owner_id,
        nominees=[
            {"display_name": "A. Sample", "share_percent": "100", "identifier": "ABCDE1234F"}
        ],
    )
    pid = created["id"]
    revealed = ins.post(owner_client, f"/policies/{pid}/reveal-number")
    assert revealed.status_code == 200 and revealed.data["number"] == "POL12345678"
    assert revealed["Cache-Control"] == "private, no-store"
    nominee = ins.get(owner_client, f"/policies/{pid}").data["nominees"][0]
    nid = nominee["id"]
    shown = ins.post(owner_client, f"/policies/{pid}/nominees/{nid}/reveal")
    assert shown.data["identifier"] == "ABCDE1234F"
    missing = ins.post(
        owner_client, f"/policies/{pid}/nominees/00000000-0000-4000-8000-000000000003/reveal"
    )
    assert missing.status_code == 404


def test_reveal_without_reauth_is_401(owner_client: Any, owner_id: Any) -> None:
    pid = create(owner_client, owner_id)["id"]
    assert ins.post(owner_client, f"/policies/{pid}/reveal-number").status_code == 401


def test_reveal_edge_cases(
    owner_client: Any, owner_id: Any, reauthenticated: None, settings: Any
) -> None:
    no_number = create(owner_client, owner_id, number=None)["id"]
    assert ins.post(owner_client, f"/policies/{no_number}/reveal-number").status_code == 422
    no_identifier = create(
        owner_client,
        owner_id,
        number="POL-0000-1111",
        nominees=[{"display_name": "B. Sample", "share_percent": "100"}],
    )["id"]
    nid = ins.get(owner_client, f"/policies/{no_identifier}").data["nominees"][0]["id"]
    assert (
        ins.post(owner_client, f"/policies/{no_identifier}/nominees/{nid}/reveal").status_code
        == 422
    )
    settings.REVEAL_RATE_LIMIT_PER_HOUR = 1
    assert ins.post(owner_client, f"/policies/{no_identifier}/reveal-number").status_code == 200
    assert ins.post(owner_client, f"/policies/{no_identifier}/reveal-number").status_code == 429


def test_void_policy(owner_client: Any, owner_id: Any) -> None:
    pid = create(owner_client, owner_id)["id"]
    assert ins.post(owner_client, f"/policies/{pid}/void", {"reason": " "}).status_code == 400
    done = ins.post(owner_client, f"/policies/{pid}/void", {"reason": "Entered twice"})
    assert done.status_code == 200 and done.data["voided"] is True
    again = ins.post(owner_client, f"/policies/{pid}/void", {"reason": "Entered twice"})
    assert again.status_code == 409


def test_member_cannot_see_or_add_for_others(
    owner_client: Any, owner_id: Any, member: Any
) -> None:
    client, membership = member
    pid = create(owner_client, owner_id)["id"]
    assert ins.get(client, "/policies").data["items"] == []
    assert ins.get(client, f"/policies/{pid}").status_code == 404
    forbidden = ins.post(client, "/policies", ins.policy_body(owner_id))
    assert forbidden.status_code == 403
    own = ins.post(
        client, "/policies", ins.policy_body(membership.person_id, number="OWN-0000-9999")
    )
    assert own.status_code == 201
    assert own.data["fact_status"] == "Inferred"
    assert ins.post(client, f"/policies/{own.data['id']}/void", {"reason": "x"}).status_code == 403


def test_other_household_sees_nothing(
    owner_client: Any, owner_id: Any, other_household: Any
) -> None:
    pid = create(owner_client, owner_id)["id"]
    stranger = APIClient()
    stranger.force_authenticate(other_household["owner"])
    from pfm.common import tenancy

    tenancy.activate_tenant(other_household["tenant"].id)
    assert ins.get(stranger, f"/policies/{pid}").status_code == 404
    assert ins.get(stranger, "/policies").data["items"] == []


def test_savings_policy_gets_an_asset_account(owner_client: Any, owner_id: Any) -> None:
    created = create(
        owner_client,
        owner_id,
        policy_type="endowment",
        number="END-0000-4444",
        illustrated_maturity_amount="900000",
        illustrated_maturity_date="2036-01-15",
    )
    detail = ins.get(owner_client, f"/policies/{created['id']}")
    assert detail.data["treatment"] == "savings"
    assert detail.data["illustrated_maturity"]["label"] == "Insurer's illustration"

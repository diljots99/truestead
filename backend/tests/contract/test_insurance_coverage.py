"""T061/T062/T107: the coverage view, rules of thumb, targets and settings."""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.identity.infrastructure.models import Membership
from pfm.insurance.application.ports import AssetRef
from tests.support import insurance as ins

fakes = ins.fakes  # the shared fixture, made available to this module


@pytest.fixture
def owner_id(household: Any) -> Any:
    return Membership.objects.get(user=household["owner"]).person_id


def test_rules_are_seeded_and_editable(owner_client: Any) -> None:
    rules = ins.get(owner_client, "/coverage/rules")
    assert rules.status_code == 200 and rules.data
    life = next(r for r in rules.data if r["cover_type"] == "life")
    changed = ins.patch(owner_client, f"/coverage/rules/{life['id']}", {"label": "Mine"})
    assert changed.data["label"] == "Mine"
    assert (
        ins.patch(owner_client, f"/coverage/rules/{life['id']}", {"min_value": "0"}).status_code
        == 422
    )
    ghost = ins.patch(owner_client, f"/coverage/rules/{uuid.uuid4()}", {"label": "x"})
    assert ghost.status_code == 404


def test_member_cannot_touch_rules(owner_client: Any, member: Any) -> None:
    client, _ = member
    assert ins.get(client, "/coverage/rules").status_code == 403
    assert ins.patch(client, f"/coverage/rules/{uuid.uuid4()}", {"label": "x"}).status_code == 403
    assert ins.patch(client, "/settings", {"stale_value_months": 12}).status_code == 403


def test_coverage_view_per_person_and_asset(owner_client: Any, owner_id: Any, fakes: Any) -> None:
    fakes.assets.items = [AssetRef(uuid.uuid4(), "Family car", "motor", owner_id)]
    ins.post(owner_client, "/policies", ins.policy_body(owner_id, number=None))
    ins.post(
        owner_client,
        "/policies",
        ins.policy_body(
            owner_id,
            policy_type="motor",
            number=None,
            premium=None,
            sum_assured=None,
            assets=[{"asset_label": "Scooter"}, {"asset_id": str(fakes.assets.items[0].id)}],
        ),
    )
    view = ins.get(owner_client, "/coverage").data
    person = view["people"][0]
    assert person["health"] and person["no_health_cover"] is False
    labels = {a["label"] for a in view["assets"]}
    assert {"Family car", "Scooter"} <= labels
    assert view["offered_rules"]


def test_targets_lifecycle(owner_client: Any, owner_id: Any, fakes: Any) -> None:
    fakes.income.value = Decimal("1200000")
    fakes.loans.value = Decimal("300000")
    ins.post(
        owner_client,
        "/policies",
        ins.policy_body(
            owner_id,
            policy_type="term_life",
            number=None,
            premium=None,
            sum_assured="10000000",
        ),
    )
    rule = next(
        r for r in ins.get(owner_client, "/coverage/rules").data if r["cover_type"] == "life"
    )
    too_low = ins.post(
        owner_client,
        "/coverage/targets",
        {
            "cover_type": "life",
            "scope": "person",
            "person_id": str(owner_id),
            "parameter": "0.1",
            "rule_id": rule["id"],
        },
    )
    assert too_low.status_code == 422
    adopted = ins.post(
        owner_client,
        "/coverage/targets",
        {
            "cover_type": "life",
            "scope": "person",
            "person_id": str(owner_id),
            "parameter": rule["min_value"],
            "rule_id": rule["id"],
        },
    )
    assert adopted.status_code == 201, adopted.data
    target = adopted.data["targets"][0]
    assert target["target_status"] == "Known" and target["rule_label"]
    own = ins.post(
        owner_client,
        "/coverage/targets",
        {
            "cover_type": "health",
            "scope": "family",
            "basis": "fixed_amount",
            "parameter": "2500000",
        },
    )
    assert len(own.data["targets"]) == 2
    retired = ins.post(owner_client, f"/coverage/targets/{target['id']}/retire")
    assert len(retired.data["targets"]) == 1
    assert ins.post(owner_client, f"/coverage/targets/{target['id']}/retire").status_code == 409
    assert ins.post(owner_client, f"/coverage/targets/{uuid.uuid4()}/retire").status_code == 404


def test_target_validation(owner_client: Any) -> None:
    assert (
        ins.post(
            owner_client,
            "/coverage/targets",
            {"cover_type": "life", "scope": "family", "parameter": "1"},
        ).status_code
        == 400
    )
    stranger = ins.post(
        owner_client,
        "/coverage/targets",
        {
            "cover_type": "life",
            "scope": "person",
            "person_id": str(uuid.uuid4()),
            "basis": "fixed_amount",
            "parameter": "1",
        },
    )
    assert stranger.status_code == 422
    missing_rule = ins.post(
        owner_client,
        "/coverage/targets",
        {"cover_type": "life", "scope": "family", "parameter": "1", "rule_id": str(uuid.uuid4())},
    )
    assert missing_rule.status_code == 404


def test_member_view_depends_on_sharing_setting(
    owner_client: Any, owner_id: Any, member: Any
) -> None:
    client, _ = member
    ins.post(owner_client, "/policies", ins.policy_body(owner_id, number=None))
    assert len(ins.get(client, "/coverage").data["people"]) == 1
    changed = ins.patch(owner_client, "/settings", {"share_coverage_view_with_members": True})
    assert changed.data["share_coverage_view_with_members"] is True
    shared = ins.get(client, "/coverage").data
    assert len(shared["people"]) >= 2 and shared["targets"] == []


def test_settings_validation(owner_client: Any) -> None:
    current = ins.get(owner_client, "/settings")
    assert current.data["renewal_reminder_days"]
    ok = ins.patch(
        owner_client,
        "/settings",
        {
            "renewal_reminder_days": [7, 30],
            "urgent_days_before_grace_end": 5,
            "stale_value_months": 6,
            "match_window_days": 10,
            "match_tolerance_amount": "5",
            "default_grace_days_by_type": {"term_life": 30},
        },
    )
    assert ok.status_code == 200 and ok.data["renewal_reminder_days"] == [30, 7]
    for bad in (
        {"renewal_reminder_days": [0]},
        {"urgent_days_before_grace_end": 0},
        {"match_tolerance_amount": "-1"},
        {"default_grace_days_by_type": {"term_life": -1}},
    ):
        assert ins.patch(owner_client, "/settings", bad).status_code in (400, 422)

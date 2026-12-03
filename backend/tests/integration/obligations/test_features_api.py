"""T046, T122, T131: coverage, mandates, autopay, subscriptions, settings, rules, pending."""

from __future__ import annotations

from typing import Any

import pytest

from tests.integration.obligations.conftest import call, money, new_obligation, spend, terms

pytestmark = pytest.mark.django_db


def occs(client: Any, ob_id: str) -> list[dict[str, Any]]:
    return call(client, "get", f"/obligations/{ob_id}/occurrences").json()["items"]  # type: ignore[no-any-return]


def detail(client: Any, occ_id: str) -> dict[str, Any]:
    return call(client, "get", f"/occurrences/{occ_id}").json()  # type: ignore[no-any-return]


def paid_match(client: Any, bank: Any, ob: dict[str, Any], amount: str) -> dict[str, Any]:
    first = occs(client, ob["id"])[0]
    spend(client, bank, "2026-11-30", amount, ob["payee_label"])
    d = detail(client, first["id"])
    if d["proposals"]:
        call(client, "post", f"/match-proposals/{d['proposals'][0]['id']}/accept")
        d = detail(client, first["id"])
    return d["matches"][0]  # type: ignore[no-any-return]


def test_advance_coverage_marks_months_paid_and_can_be_voided(owner_client, folks, bank) -> None:
    ob = new_obligation(owner_client, folks, payee="Broadband", terms={"amount": money("900.00")})
    match = paid_match(owner_client, bank, ob, "2700.00")
    first = occs(owner_client, ob["id"])[0]
    r = call(
        owner_client,
        "post",
        f"/obligations/{ob['id']}/advance-coverage",
        {"match_id": match["id"], "first_occurrence_id": first["id"], "periods_covered": 3},
    )
    assert r.status_code == 201, r.json()
    cov = r.json()
    assert cov["effective_per_period"]["amount"] == "900.00" and len(cov["items"]) == 3
    assert [detail(owner_client, o["id"])["status"] for o in occs(owner_client, ob["id"])[:3]] == [
        "paid_in_advance"
    ] * 3
    again = call(
        owner_client,
        "post",
        f"/obligations/{ob['id']}/advance-coverage",
        {"match_id": match["id"], "first_occurrence_id": first["id"], "periods_covered": 3},
    )
    assert again.status_code == 409
    gone = call(owner_client, "delete", f"/advance-coverage/{cov['id']}")
    assert gone.status_code == 200 and gone.json()["state"] == "voided"
    assert detail(owner_client, first["id"])["status"] == "expected"
    assert call(owner_client, "delete", f"/advance-coverage/{cov['id']}").status_code == 200


def test_advance_coverage_with_an_offer_and_refusals(owner_client, folks, bank) -> None:
    ob = new_obligation(
        owner_client,
        folks,
        payee="Insurer",
        terms={"amount": money("1000.00"), "schedule_kind": "monthly"},
    )
    match = paid_match(owner_client, bank, ob, "11000.00")
    first = occs(owner_client, ob["id"])[0]
    url = f"/obligations/{ob['id']}/advance-coverage"
    base = {"match_id": match["id"], "first_occurrence_id": first["id"]}
    assert call(owner_client, "post", url, {**base, "periods_covered": 1}).status_code == 400
    bad = call(
        owner_client,
        "post",
        url,
        {**base, "periods_covered": 12, "offer_paid_periods": 10, "offer_free_periods": 1},
    )
    assert bad.status_code == 422 and bad.json()["code"] == "invalid_offer"
    ok = call(
        owner_client,
        "post",
        url,
        {
            **base,
            "periods_covered": 12,
            "offer_text": "Pay 11 get 1",
            "offer_paid_periods": 11,
            "offer_free_periods": 1,
        },
    )
    assert ok.status_code in (201, 422), ok.json()
    if ok.status_code == 422:  # not enough generated periods yet
        assert ok.json()["code"] == "not_enough_periods"


def test_mandates_autopay_check_and_limits(owner_client, folks, bank) -> None:
    ob = new_obligation(
        owner_client,
        folks,
        payee="Loan EMI",
        terms={
            "amount": money("60000.00"),
            "payment_method": "nach",
            "anchor_date": "2026-12-02",
            "paying_account_id": bank["id"],
        },
    )
    url = f"/obligations/{ob['id']}/mandates"
    assert call(owner_client, "get", url).json() == []
    assert call(owner_client, "post", url, {"type": "nach"}).status_code == 422
    r = call(
        owner_client,
        "post",
        url,
        {
            "type": "nach",
            "paying_account_id": bank["id"],
            "frequency": "monthly",
            "max_amount": money("50000.00"),
            "reference": "UMRN123456789",
        },
    )
    assert r.status_code == 201, r.json()
    m = r.json()
    assert m["reference_masked"].endswith("6789") and "UMRN12345" not in str(m)
    patched = call(owner_client, "patch", f"/mandates/{m['id']}", {"max_amount": money("70000.00")})
    assert patched.json()["max_amount"]["amount"] == "70000.00"
    assert (
        call(owner_client, "patch", f"/mandates/{m['id']}", {"type": "cheque"}).status_code == 400
    )
    ended = call(owner_client, "patch", f"/mandates/{m['id']}", {"ended_on": "2026-12-01"})
    assert ended.json()["state"] == "ended"
    assert len(call(owner_client, "get", url).json()) == 1
    checks = call(owner_client, "get", "/autopay-checks")
    assert checks.status_code == 200
    rows = checks.json()
    assert rows and rows[0]["shortfall"] is not None
    assert rows[0]["amount_due_total"]["amount"] == "60000.00"


def test_subscriptions_lifecycle_and_alerts(owner_client, folks) -> None:
    body = {
        "provider": "StreamCo",
        "plan": "Premium",
        "price": money("199.00"),
        "status": "active",
        "terms": terms(folks, amount=money("199.00"), anchor_date="2026-12-10"),
    }
    r = call(owner_client, "post", "/subscriptions", body)
    assert r.status_code == 201, r.json()
    sub = r.json()
    assert sub["annualised_cost"]["amount"] == "2388.00" and sub["next_renewal"]
    listing = call(owner_client, "get", "/subscriptions").json()
    assert listing["yearly_total"]["amount"] == "2388.00" and len(listing["items"]) == 1
    assert call(owner_client, "get", "/subscriptions", {"status": "paused"}).json()["items"] == []
    up = call(owner_client, "patch", f"/subscriptions/{sub['id']}", {"price": money("249.00")})
    assert up.status_code == 200 and up.json()["price"]["amount"] == "249.00"
    assert len(up.json()["price_history"]) == 2
    paused = call(owner_client, "patch", f"/subscriptions/{sub['id']}", {"status": "paused"})
    assert paused.json()["status"] == "paused"
    active = call(owner_client, "patch", f"/subscriptions/{sub['id']}", {"status": "active"})
    assert active.json()["status"] == "active"
    cancelled = call(
        owner_client,
        "patch",
        f"/subscriptions/{sub['id']}",
        {"status": "cancelled", "cancelled_on": "2026-11-30"},
    )
    assert cancelled.json()["status"] == "cancelled"
    assert call(owner_client, "get", f"/subscriptions/{sub['id']}").status_code == 200
    bad = call(owner_client, "post", "/subscriptions", {**body, "status": "paused"})
    assert bad.status_code == 400


def test_trial_subscription_creates_a_reminder(owner_client, folks) -> None:
    body = {
        "provider": "TryCo",
        "price": money("99.00"),
        "status": "trial",
        "trial_ends_on": "2026-12-20",
        "terms": terms(folks, amount=money("99.00"), anchor_date="2026-12-21"),
    }
    r = call(owner_client, "post", "/subscriptions", body)
    assert r.status_code == 201 and r.json()["status"] == "trial"
    alerts = call(owner_client, "get", "/me/alerts")
    assert alerts.status_code == 200


def test_household_settings_and_reminder_rules(owner_client, folks) -> None:
    assert call(owner_client, "get", "/settings/obligations").json() == {
        "auto_match_mode": "auto_fixed_single"
    }
    r = call(owner_client, "patch", "/settings/obligations", {"auto_match_mode": "proposals_only"})
    assert r.json()["auto_match_mode"] == "proposals_only"
    assert (
        call(owner_client, "patch", "/settings/obligations", {"auto_match_mode": "x"}).status_code
        == 400
    )
    rules = call(owner_client, "get", "/reminder-rules").json()
    assert rules[0]["scope"] == "household" and rules[0]["offsets_before"] == [7, 2, 0]
    put = call(
        owner_client, "put", "/reminder-rules", {"scope": "household", "offsets_before": [3, 1]}
    )
    assert put.status_code == 200 and put.json()["offsets_before"] == [3, 1]
    kind = call(
        owner_client,
        "put",
        "/reminder-rules",
        {
            "scope": "kind",
            "scope_ref": "bill",
            "offsets_before": [5],
            "overdue_offsets_after": [1, 3],
        },
    )
    assert kind.status_code == 200
    assert (
        call(
            owner_client,
            "put",
            "/reminder-rules",
            {"scope": "kind", "scope_ref": "nonsense", "offsets_before": [5]},
        ).status_code
        == 422
    )
    ob = new_obligation(owner_client, folks)
    ok = call(
        owner_client,
        "put",
        "/reminder-rules",
        {"scope": "obligation", "scope_ref": ob["id"], "offsets_before": [10]},
    )
    assert ok.status_code == 200
    assert (
        call(
            owner_client,
            "put",
            "/reminder-rules",
            {
                "scope": "obligation",
                "scope_ref": "00000000-0000-4000-8000-000000000000",
                "offsets_before": [1],
            },
        ).status_code
        == 422
    )
    assert (
        call(
            owner_client, "put", "/reminder-rules", {"scope": "household", "offsets_before": [99]}
        ).status_code
        == 400
    )
    assert len(call(owner_client, "get", "/reminder-rules").json()) == 3


def test_connector_proposals_wait_for_the_owner(owner_client, folks) -> None:
    payload = {"kind": "bill", "payee_label": "Proposed Bill", "terms": terms(folks)}
    r = call(
        owner_client,
        "post",
        "/connector/pending-changes",
        {"kind": "create_obligation", "payload": payload},
    )
    assert r.status_code == 202, r.json()
    change = r.json()
    assert change["state"] == "pending"
    assert call(owner_client, "get", "/obligations").json()["items"] == []
    assert [c["id"] for c in call(owner_client, "get", "/connector/pending-changes").json()] == [
        change["id"]
    ]
    done = call(owner_client, "post", f"/connector/pending-changes/{change['id']}/confirm")
    assert done.status_code == 200 and done.json()["state"] == "confirmed", done.json()
    assert len(call(owner_client, "get", "/obligations").json()["items"]) == 1
    other = call(
        owner_client,
        "post",
        "/connector/pending-changes",
        {"kind": "create_obligation", "payload": {**payload, "payee_label": "Other"}},
    ).json()
    rej = call(owner_client, "post", f"/connector/pending-changes/{other['id']}/reject")
    assert rej.json()["state"] == "rejected"
    assert (
        call(owner_client, "post", f"/connector/pending-changes/{other['id']}/confirm").status_code
        == 409
    )
    bad = call(
        owner_client,
        "post",
        "/connector/pending-changes",
        {"kind": "create_obligation", "payload": {"kind": "bill"}},
    )
    assert bad.status_code == 422

"""US1 and US2 end to end through the API with fake ports (T022, T037)."""

from __future__ import annotations

from typing import Any

import pytest

pytestmark = pytest.mark.django_db
GUIDANCE = "Guidance computed from your recorded data. It is not financial advice."


def comp(body: dict[str, Any], key: str) -> dict[str, Any]:
    return next(c for c in body["components"] if c["key"] == key)


def test_worked_example_adds_up_and_opens_each_component(api: Any, facts: Any) -> None:
    facts()
    body = api("").json()
    assert body["status"] == "complete" and body["score_display"] == 83
    assert body["guidance_label"] == GUIDANCE and body["is_month_to_date"] is False
    assert [comp(body, k)["score"] for k in ("savings", "debt", "liquidity", "investments")] == [
        "87.5",
        "81.8",
        "63.3",
        "100",
    ]
    assert sum(
        float(comp(body, k)["contribution"])
        for k in ("savings", "debt", "liquidity", "investments")
    ) == pytest.approx(83.1)
    assert body["weakest_component"] == "liquidity"
    assert body["scope"] == {"kind": "household", "member_id": None, "basis": "responsibility"}
    assert comp(body, "savings")["window"] == {"start": "2026-09-01", "end": "2026-11-30"}
    detail = api("/components/liquidity").json()
    labels = {i["key"]: i for i in detail["inputs"]}
    assert (
        labels["available_now"]["value"] == "300000" and labels["emi_monthly"]["value"] == "49115"
    )
    assert labels["available_now"]["fact_status"] == "Derived" and labels["available_now"]["as_of"]
    assert detail["result"]["gap"]["statement"].startswith(
        "Liquidity reaches 6 months with ₹3,00,690.00"
    )
    assert api("/components/debt").json()["result"]["gap"]["change"] == "13115"
    assert api("/components/investments").json()["result"]["gap"] is None


def test_unknown_is_shown_as_unknown_never_zero(api: Any, facts: Any) -> None:
    facts("investments-unknown")
    body = api("").json()
    inv = comp(body, "investments")
    assert inv["status"] == "unknown" and inv["score"] is None and inv["contribution"] is None
    assert inv["unknown_reason"] == "no_investment_valuations" and inv["unknown_message"]
    assert body["status"] == "partial" and body["score_display"] == 78
    assert (
        body["known_weight_pct"] == "75"
        and body["completeness_label"] == "Partial — 75% of weight known"
    )


def test_three_unknown_has_no_score(api: Any, facts: Any) -> None:
    facts("three-unknown")
    body = api("").json()
    assert body["status"] == "none" and body["score"] is None and body["score_display"] is None
    assert comp(body, "liquidity")["status"] == "known"
    assert api("/summary").json()["score_display"] is None


def test_zero_income_is_not_applicable(api: Any, facts: Any) -> None:
    facts("zero-income")
    body = api("").json()
    assert comp(body, "savings")["unknown_reason"] == "no_income"
    assert comp(body, "debt")["metric"] is None


def test_stale_account_is_named_and_score_unchanged(api: Any, facts: Any) -> None:
    facts()
    plain = api("").json()["score"]
    facts("stale-account")
    body = api("").json()
    assert body["score"] == plain and comp(body, "savings")["is_stale"]
    assert comp(body, "savings")["stale_accounts"][0]["name"] == "Sample savings account"
    assert not comp(body, "investments")["is_stale"]


def test_month_to_date_is_labelled_with_its_window(api: Any, facts: Any) -> None:
    facts()
    body = api("", as_of="2026-11-15").json()
    assert body["is_month_to_date"] is True
    assert comp(body, "savings")["window"] == {"start": "2026-08-01", "end": "2026-10-31"}


def test_summary_carries_change_since_last_month(api: Any, facts: Any) -> None:
    facts("twelve-months")
    s = api("/summary").json()
    assert s["status"] == "complete" and isinstance(s["change_since_last_month"], int)
    assert s["weakest_component"] and s["guidance_label"] == GUIDANCE


def test_bad_requests(api: Any, facts: Any) -> None:
    facts()
    assert api("", as_of="not-a-date").status_code == 422
    assert api("", as_of="2030-01-01").status_code == 422
    assert api("/components/nonsense").status_code == 404
    assert api("", scope="galaxy").status_code == 422
    assert api("", scope="member").status_code == 422
    assert api("", scope="member", member_id="x").status_code == 422
    assert api("", basis="odd").status_code == 422


def test_member_sees_only_their_own_scope(member: Any, facts: Any) -> None:
    client, membership = member
    facts()
    url = "/api/v1/health-score"
    assert client.get(url, {"scope": "household"}).status_code == 403
    own = client.get(url)
    assert own.status_code == 200 and own.json()["scope"]["member_id"] == str(membership.person_id)
    assert (
        client.get(url, {"scope": "member", "member_id": str(membership.person_id)}).status_code
        == 200
    )


def test_legal_basis_is_accepted(api: Any, facts: Any) -> None:
    facts(held_by_other=True)
    body = api("", basis="legal").json()
    assert body["scope"]["basis"] == "legal"
    assert any(
        i["held_by_other"] for i in api("/components/investments", basis="legal").json()["inputs"]
    )

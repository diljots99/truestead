"""Quickstart scenarios 1, 2, 3, 5, 6, 10 and 12 with the spec's hand-computed figures."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from tests.integration.goals.test_flows import G, make, owner_person

pytestmark = pytest.mark.django_db


def post(client: Any, url: str, body: dict[str, Any], key: str) -> Any:
    return client.post(url, body, format="json", HTTP_IDEMPOTENCY_KEY=key)


def money(amount: str) -> dict[str, str]:
    return {"amount": amount, "currency": "INR"}


def test_scenario_1_wedding_is_backed_by_real_money(owner_client: Any, fakes: Any) -> None:
    me = owner_person()
    sbi = fakes.account("220000.00", shares={me: Decimal("220000")}, label="SBI savings")
    hdfc = fakes.account("300000.00", shares={me: Decimal("300000")}, label="HDFC savings")
    goal = make(
        owner_client, "w", name="Wedding", target_amount=money("800000.00"),
        target_date="2027-12-01", type="wedding",
    )  # fmt: skip
    gid = goal["id"]
    link = {"source_kind": "account", "source_id": str(sbi)}
    assert post(owner_client, f"{G}/{gid}/sources", link, "w1").status_code == 201
    earmark = {"account_id": str(hdfc), "amount": "100000.00"}
    assert post(owner_client, f"{G}/{gid}/earmarks", earmark, "w2").status_code == 201
    progress = owner_client.get(f"{G}/{goal['id']}/progress").json()
    assert progress["counted"]["amount"] == "320000.00" and progress["percent"] == "40.0"
    assert progress["label"] == "fact" and len(progress["sources"]) == 2
    summary = owner_client.get(f"/api/v1/financial-accounts/{hdfc}/earmark-summary").json()
    assert summary["free_balance"]["amount"] == "200000.00"
    assert fakes.accounts.items[hdfc].value_inr == Decimal("300000.00")  # the balance never moves


def test_scenario_2_over_earmark_waterfall_follows_priority(owner_client: Any, fakes: Any) -> None:
    me = owner_person()
    acct = fakes.account("120000.00", shares={me: Decimal("120000")})
    wedding = make(owner_client, "o1", name="Wedding")
    vacation = make(owner_client, "o2", name="Vacation")
    for gid, amount, key in (
        (wedding["id"], "100000.00", "o3"),
        (vacation["id"], "50000.00", "o4"),
    ):
        assert post(
            owner_client, f"{G}/{gid}/earmarks", {"account_id": str(acct), "amount": amount}, key
        ).status_code == 201  # fmt: skip
    summary = owner_client.get(f"/api/v1/financial-accounts/{acct}/earmark-summary").json()
    assert summary["over_earmarked"] is True
    assert summary["over_earmark_amount"]["amount"] == "30000.00"
    first = owner_client.get(f"{G}/{wedding['id']}/progress").json()
    second = owner_client.get(f"{G}/{vacation['id']}/progress").json()
    assert first["counted"]["amount"] == "100000.00"
    assert second["counted"]["amount"] == "20000.00"
    assert second["sources"][0]["shortfall"]["amount"] == "30000.00"


def test_scenario_3_a_linked_account_cannot_be_linked_or_earmarked_again(
    owner_client: Any, fakes: Any
) -> None:
    me = owner_person()
    sbi = fakes.account("220000.00", shares={me: Decimal("220000")})
    one, two = make(owner_client, "x1"), make(owner_client, "x2")
    link = {"source_kind": "account", "source_id": str(sbi)}
    assert post(owner_client, f"{G}/{one['id']}/sources", link, "x3").status_code == 201
    assert post(owner_client, f"{G}/{two['id']}/sources", link, "x4").status_code == 409
    refused = post(
        owner_client, f"{G}/{two['id']}/earmarks", {"account_id": str(sbi), "amount": "10.00"}, "x5"
    )
    assert refused.status_code == 409


def test_scenario_5_no_money_linked_is_zero_and_not_a_projection(
    owner_client: Any, fakes: Any
) -> None:
    goal = make(owner_client, "n")
    progress = owner_client.get(f"{G}/{goal['id']}/progress").json()
    assert progress["no_money_linked"] is True and progress["counted"]["amount"] == "0.00"
    projection = owner_client.get(f"{G}/{goal['id']}/projection").json()
    assert projection["label"] == "estimate"
    assert projection["projections"] == []


def test_scenario_6_emergency_fund_target_in_words(owner_client: Any, fakes: Any) -> None:
    from pfm.goals.application import ports as p

    fakes.essential.result = p.Essential(Decimal("60000"), False)
    fakes.emi.result = Decimal("49115")
    goal = make(owner_client, "ef", type="emergency_fund", emergency_months=6, target_amount=None)
    method = owner_client.get(f"{G}/{goal['id']}/emergency-fund").json()
    assert method["computed_target"]["amount"] == "654690.00"
    assert "6" in method["explanation"]
    override = owner_client.patch(
        f"{G}/{goal['id']}/emergency-fund", {"override_target": "700000"}, format="json"
    )
    assert override.status_code == 200
    kept = owner_client.get(f"{G}/{goal['id']}/emergency-fund").json()
    assert kept["computed_target"]["amount"] == "654690.00"


def test_scenario_10_inflation_adjusted_target(owner_client: Any, fakes: Any) -> None:
    plain = make(owner_client, "i0", target_amount=money("200000.00"), target_date="2028-11-30")
    assert owner_client.get(f"{G}/{plain['id']}/progress").json()["target"]["kind"] != (
        "inflation_adjusted"
    )
    goal = make(
        owner_client, "i1", target_amount=money("200000.00"), target_date="2028-11-30",
        inflation_rate="0.06",
    )  # fmt: skip
    target = owner_client.get(f"{G}/{goal['id']}/progress").json()["target"]
    assert target["kind"] == "inflation_adjusted"
    assert target["entered"]["amount"] == "200000.00"
    assert target["effective"]["amount"] == "224720.00"
    assert "6" in target["inflation_note"] or "0.06" in target["inflation_note"]


def test_scenario_12_overview_states_the_gap_without_advice(owner_client: Any, fakes: Any) -> None:
    from pfm.goals.application import ports as p

    fakes.savings.result = p.Savings(Decimal("60000"), None)
    for i in range(3):
        make(
            owner_client, f"v{i}", target_date="2027-11-30",
            target_amount=money(["480000.00", "240000.00", "180000.00"][i]),
        )  # fmt: skip
    body = owner_client.get(f"{G}/overview").json()
    assert body["required_monthly_total"]["amount"] == "75000.00"
    assert body["difference"] == {"kind": "shortfall", "amount": money("15000.00")}
    assert "recommend" not in str(body).lower()

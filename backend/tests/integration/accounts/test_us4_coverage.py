"""T078: US4 scenarios 1 to 3 and the contract of the coverage endpoints (clock: 2026-11-20)."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.accounts.infrastructure.models import FinancialAccount, Statement
from tests.contract.test_accounts_us1 import properties
from tests.integration.accounts.conftest import inr, post

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _mid_november(fixed_clock: Any) -> None:
    from pfm.common import clock as clock_module

    clock_module.set_clock(clock_module.FixedClock(dt.datetime(2026, 11, 20, 6, 30, tzinfo=dt.UTC)))


def add(client: APIClient, account_id: str, start: str, end: str, state: str = "reconciled") -> str:
    made = post(
        client,
        "/statements",
        {
            "account_id": account_id,
            "period_start": start,
            "period_end": end,
            "opening_balance": inr("0.00"),
            "closing_balance": inr("0.00"),
        },
    )
    assert made.status_code == 201, made.json()
    Statement.objects.filter(id=made.json()["id"]).update(state=state)
    return made.json()["id"]  # type: ignore[no-any-return]


def months(client: APIClient, account_id: str, query: str = "") -> dict[str, str]:
    body = client.get(f"/api/v1/financial-accounts/{account_id}/coverage{query}").json()
    return {m["month"]: m["state"] for m in body["months"]}


@pytest.fixture
def savings(register: Any) -> dict[str, Any]:
    return register(open_date="2026-04-01", opening_balance=inr("0.00")).json()  # type: ignore[no-any-return]


def test_scenario_1_missing_months_are_named_and_the_current_month_is_not_yet_due(
    owner_client: APIClient, savings: dict[str, Any]
) -> None:
    for start, end in (
        ("2026-04-01", "2026-04-30"),
        ("2026-05-01", "2026-05-31"),
        ("2026-06-01", "2026-06-30"),
        ("2026-08-01", "2026-08-31"),
    ):
        add(owner_client, savings["id"], start, end)
    assert months(owner_client, savings["id"], "?from=2026-03") == {
        "2026-03": "not_applicable",
        "2026-04": "reconciled",
        "2026-05": "reconciled",
        "2026-06": "reconciled",
        "2026-07": "missing",
        "2026-08": "reconciled",
        "2026-09": "missing",
        "2026-10": "missing",
        "2026-11": "not_yet_due",
    }


def test_scenario_2_a_cycle_across_two_months_is_partial_with_its_uncovered_days(
    owner_client: APIClient, savings: dict[str, Any]
) -> None:
    sid = add(owner_client, savings["id"], "2026-10-15", "2026-11-14", "received")
    body = owner_client.get(
        f"/api/v1/financial-accounts/{savings['id']}/coverage?from=2026-10&to=2026-11"
    ).json()
    assert set(body) == properties("AccountCoverage")
    october = body["months"][0]
    assert set(october) == properties("CoverageMonth") - {"cash_count_ids"}
    assert october["state"] == "partial" and october["statement_ids"] == [sid]
    assert october["uncovered_ranges"] == [{"from": "2026-10-01", "to": "2026-10-14"}]
    assert body["months"][1]["state"] == "not_yet_due"


def test_scenario_3_every_gap_across_accounts_is_listed_oldest_first(
    owner_client: APIClient, savings: dict[str, Any], register: Any
) -> None:
    other = register(
        nickname="SBI Savings",
        institution_code="SBI",
        last4="5678",
        open_date="2026-09-01",
        opening_balance=inr("0.00"),
    ).json()
    wallet = register(
        type="cash_wallet",
        institution_code=None,
        nickname="Wallet",
        open_date="2026-01-01",
        opening_balance=inr("0.00"),
    ).json()
    add(owner_client, savings["id"], "2026-04-01", "2026-09-30")
    add(owner_client, other["id"], "2026-09-01", "2026-09-30", "received")
    page = owner_client.get("/api/v1/coverage").json()
    assert set(page) == {"next_cursor", "results"} and page["next_cursor"] is None
    rows = [(r["month"], r["account"]["nickname"], r["state"]) for r in page["results"]]
    assert rows == [
        ("2026-09", "SBI Savings", "received_not_reconciled"),
        ("2026-10", "HDFC Savings", "missing"),
        ("2026-10", "SBI Savings", "missing"),
    ]
    assert set(page["results"][0]) == (properties("CoverageMonth") | {"account"}) - {
        "cash_count_ids"
    }
    assert not any(r["account"]["id"] == wallet["id"] for r in page["results"])  # cash: never a gap


def test_an_account_whose_statements_are_not_expected_has_no_gaps_and_the_owner_can_change_it(
    owner_client: APIClient, savings: dict[str, Any]
) -> None:
    changed = owner_client.patch(
        f"/api/v1/financial-accounts/{savings['id']}", {"statements_expected": False}, format="json"
    )
    assert changed.status_code == 200, changed.json()
    assert set(months(owner_client, savings["id"], "?from=2026-04").values()) == {
        "not_applicable",
        "not_yet_due",
    }
    assert owner_client.get("/api/v1/coverage").json()["results"] == []
    assert FinancialAccount.objects.get(id=savings["id"]).statements_expected is False


def test_coverage_pages_validates_input_and_respects_who_can_see_the_account(
    owner_client: APIClient, savings: dict[str, Any], register: Any, member: tuple[APIClient, Any]
) -> None:
    for i in range(26):  # 26 accounts, two missing months each: more than one page of gaps
        register(
            nickname=f"Acct {i}",
            last4=f"{1000 + i}",
            open_date="2026-09-01",
            opening_balance=inr("0.00"),
        )
    first = owner_client.get("/api/v1/coverage").json()
    assert len(first["results"]) == 50 and first["next_cursor"] == "50"
    second = owner_client.get("/api/v1/coverage?cursor=50").json()
    assert second["results"] and all(
        r["month"] >= first["results"][-1]["month"] for r in second["results"]
    )
    assert owner_client.get("/api/v1/coverage?cursor=abc").status_code == 422
    base = f"/api/v1/financial-accounts/{savings['id']}/coverage"
    for bad in (
        "?from=2026-13",
        "?from=bogus",
        "?from=2026-11&to=2026-04",
        "?from=2000-01&to=2026-11",
    ):
        assert owner_client.get(base + bad).status_code == 422, bad
    client, _ = member
    assert client.get(base).status_code == 404  # the member holds none of these accounts
    assert client.get("/api/v1/coverage").json()["results"] == []

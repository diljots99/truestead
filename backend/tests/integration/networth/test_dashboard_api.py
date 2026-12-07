"""The dashboard endpoints end to end on real PostgreSQL (US1-US7 scenarios)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from pfm.accounts.infrastructure.models import FinancialAccount
from pfm.common.networth_contract import (
    Due,
    ForecastHeadline,
    InvestmentFlow,
    PayrollMonth,
)
from pfm.ledger.infrastructure.models import LedgerAccount
from tests.fakes.networth import FakeFlows, FakeForecast, FakeObligations, FakePayroll
from tests.integration.accounts.conftest import inr
from tests.support.networth import post_entry

pytestmark = pytest.mark.django_db
D = dt.date


def amount(body: dict[str, Any]) -> Decimal:
    return Decimal(body["amount"])


def ledger_of(created: dict[str, Any]) -> LedgerAccount:
    return LedgerAccount.objects.get(
        id=FinancialAccount.objects.get(id=created["id"]).ledger_account_id
    )


def test_balance_sheet_totals_lines_and_headers(api: Any, register: Any) -> None:
    register(nickname="HDFC Savings", opening_balance=inr("50000.00"))
    register(
        nickname="Cash", type="cash_wallet", institution_code=None, opening_balance=inr("2000.00")
    )
    r = api("/balance-sheet")
    assert r.status_code == 200 and r["Cache-Control"] == "private, no-store"
    body = r.json()
    assert amount(body["assets_total"]) == Decimal("52000.00") and amount(
        body["net_worth"]
    ) == Decimal("52000.00")
    assert body["complete"] and body["excludes_assets"] == 0 and not body["nothing_recorded"]
    keys = {ln["key"] for ln in body["asset_lines"]}
    assert keys == {"assets.bank_and_cash"}
    child_keys = {c["key"] for c in body["asset_lines"][0]["children"]}
    assert child_keys == {"assets.bank_and_cash.bank_account", "assets.bank_and_cash.cash"}


def test_unknown_items_are_listed_and_excluded(api: Any, register: Any) -> None:
    register(nickname="Known", opening_balance=inr("100.00"))
    register(nickname="Mystery", opening_balance=None)
    body = api("/balance-sheet").json()
    assert amount(body["assets_total"]) == Decimal("100.00")
    assert body["excludes_assets"] == 1 and not body["complete"]
    (unknown,) = api("/unknowns").json()
    assert (
        unknown["label"].startswith("Mystery")
        and unknown["reason"]["code"] == "unknown_opening_balance"
    )
    assert body["unknown_items"][0]["item_id"] == unknown["item_id"]


def test_line_drilldown_and_unknown_line(api: Any, register: Any) -> None:
    register(nickname="A", opening_balance=inr("10.00"))
    r = api("/lines/assets.bank_and_cash.bank_account")
    assert r.status_code == 200
    page = r.json()
    assert [i["label"].split(" ")[0] for i in page["results"]] == ["A"]
    assert page["results"][0]["source"]["module"] == "accounts" and page["next"] is None
    assert page["results"][0]["your_share"]["amount"] == "10.00"
    assert api("/lines/assets.nothing").status_code == 404
    assert api("/lines/assets.bank_and_cash", cursor="zzz").status_code == 422
    assert api("/lines/assets.bank_and_cash", cursor="0").status_code == 200


def test_nothing_recorded_is_not_a_zero_net_worth(api: Any) -> None:
    body = api("/balance-sheet").json()
    assert body["nothing_recorded"] and body["asset_lines"] == []


def test_both_bases_and_person_scope(api: Any, register: Any, folks: dict[str, Any]) -> None:
    register(
        nickname="Joint",
        opening_balance=inr("1000.00"),
        holders=[
            {"person_id": str(folks["owner"]), "legal_pct": "70", "responsibility_pct": "20"},
            {"person_id": str(folks["spouse"]), "legal_pct": "30", "responsibility_pct": "80"},
        ],
    )
    household = api("/balance-sheet").json()["net_worth"]["amount"]
    mine_resp = api("/balance-sheet", scope=str(folks["owner"])).json()["net_worth"]["amount"]
    mine_legal = api("/balance-sheet", scope=str(folks["owner"]), basis="legal").json()[
        "net_worth"
    ]["amount"]
    assert household == "1000.00" and mine_resp == "200.00" and mine_legal == "700.00"
    assert api("/balance-sheet", scope=str(folks["friend"])).status_code == 422
    assert api("/balance-sheet", basis="odd").status_code == 422
    assert api("/balance-sheet", scope="garbage").status_code == 422


def test_member_is_forced_to_own_scope(member: Any, accounts: dict[str, Any]) -> None:
    client, membership = member
    r = client.get("/api/v1/dashboard/balance-sheet", {"scope": "household"})
    assert r.status_code == 403 and r.json()["code"] == "not_visible"
    own = client.get("/api/v1/dashboard/balance-sheet")
    assert own.status_code == 200
    assert (
        client.get(
            "/api/v1/dashboard/balance-sheet", {"scope": str(membership.person_id)}
        ).status_code
        == 200
    )


def test_freshness_complete_to_and_setting(api: Any, register: Any, owner_client: Any) -> None:
    register(nickname="Stmt", open_date="2026-08-01")
    body = api("/freshness").json()
    assert body["stale_after_days"] == 35
    assert body["stale_accounts"][0]["reason"] == "missing_month"
    assert body["complete_to"] == "2026-07-31"
    assert body["uncategorised_count"] == 0 and body["triage_link"] is None


def test_liquidity_with_dues(api: Any, register: Any, sources: Any) -> None:
    register(nickname="HDFC", opening_balance=inr("100000.00"))
    sources(
        "obligations",
        FakeObligations(
            [
                Due("1", "EMI", D(2026, 12, 5), Decimal("12000")),
                Due("2", "Rent", D(2026, 12, 1), None),
            ]
        ),
    )
    body = api("/liquidity").json()
    assert body["immediately_available"]["amount"] == "100000.00"
    assert (
        body["dues_total"]["amount"] == "12000.00"
        and body["available_after_dues"]["amount"] == "88000.00"
    )
    assert [d["id"] for d in body["dues_unknown"]] == ["2"]
    assert body["dues_window_days"] == 30


def test_liquidity_without_obligations_source_has_no_dues(api: Any, register: Any) -> None:
    register(nickname="HDFC", opening_balance=inr("500.00"))
    body = api("/liquidity").json()
    assert body["dues"] == [] and body["available_after_dues"]["amount"] == "500.00"


def test_cash_flow_month_and_series(
    api: Any, register: Any, accounts: dict[str, Any], sources: Any
) -> None:
    created = register(nickname="HDFC", opening_balance=inr("1000.00")).json()
    bank = ledger_of(created)
    post_entry(
        D(2026, 11, 1), [(accounts["income"], "C", "100000"), (bank, "D", "100000")], kind="income"
    )
    post_entry(D(2026, 11, 5), [(accounts["expenses"], "D", "70000"), (bank, "C", "70000")])
    post_entry(D(2026, 10, 5), [(accounts["expenses"], "D", "10"), (bank, "C", "10")])
    post_entry(
        D(2026, 11, 6), [(accounts["equity"], "D", "5"), (bank, "C", "5")], kind="transfer"
    )  # no income/expense
    sources(
        "payroll",
        FakePayroll(
            [
                PayrollMonth(
                    "2026-11",
                    Decimal("6000"),
                    Decimal("6000"),
                    Decimal("0"),
                    Decimal("0"),
                    Decimal("1250"),
                    "slip-1",
                )
            ]
        ),
    )
    sources(
        "investment_flows", FakeFlows([InvestmentFlow("2026-11", Decimal("20000"), Decimal("0"))])
    )
    month = api("/cash-flow/2026-11").json()
    assert (
        month["income_take_home"]["amount"] == "100000.00"
        and month["expenses"]["amount"] == "70000.00"
    )
    assert month["income"]["amount"] == "112000.00" and month["net_savings"]["amount"] == "42000.00"
    assert month["savings_rate"] == "0.3750" and month["savings_rate_take_home_only"] == "0.3000"
    assert month["month_to_date"] and month["unknown_contribution_months"] == []
    use = month["where_it_went"]
    assert use["net_invested"]["amount"] == "20000.00" and use["loan_principal_repaid"] is None
    assert use["change_in_cash"]["amount"] == "29995.00"
    causes = {c["cause"]: c["amount"]["amount"] for c in use["difference_causes"]}
    assert causes["contributions_not_in_cash"] == "12000.00" and "not_explained" in causes
    series = api("/cash-flow", **{"from": "2026-10", "to": "2026-11"}).json()
    assert [m["month"] for m in series["months"]] == ["2026-10", "2026-11"]
    assert series["average_savings_rate"] is None or series["average_savings_rate"]


def test_cash_flow_without_payroll_names_the_unknown_months(
    api: Any, register: Any, accounts: dict[str, Any]
) -> None:
    created = register(nickname="HDFC", opening_balance=inr("0.00")).json()
    post_entry(
        D(2026, 11, 1),
        [(accounts["income"], "C", "100"), (ledger_of(created), "D", "100")],
        kind="income",
    )
    month = api("/cash-flow/2026-11").json()
    assert month["income"]["amount"] == "100.00"
    assert month["unknown_contribution_months"] == ["2026-11"]
    assert "2026-11" in month["unknown_contribution_notice"]
    assert month["where_it_went"]["net_invested"] is None


def test_cash_flow_errors(api: Any) -> None:
    assert api("/cash-flow/2027-01").status_code == 422
    assert api("/cash-flow/bad").status_code == 422
    assert api("/cash-flow/2026-13").status_code == 422
    assert (
        api("/cash-flow", **{"from": "2026-11", "to": "2026-10"}).json()["code"] == "range_reversed"
    )
    assert (
        api("/cash-flow", **{"from": "2010-01", "to": "2026-11"}).json()["code"] == "range_too_long"
    )
    assert api("/cash-flow", **{"from": "2026-1"}).status_code == 422
    assert api("/cash-flow").json()["months"][-1]["month"] == "2026-11"


def test_uncategorised_amounts_are_shown_with_a_triage_link(
    api: Any, register: Any, accounts: dict[str, Any]
) -> None:
    created = register(nickname="HDFC", opening_balance=inr("0.00")).json()
    post_entry(D(2026, 11, 5), [(accounts["expenses"], "D", "70"), (ledger_of(created), "C", "70")])
    month = api("/cash-flow/2026-11").json()
    assert month["includes_uncategorised"]["amount"] == "70.00" and month["triage_link"]
    assert api("/freshness").json()["uncategorised_count"] == 1


def test_member_attribution_follows_account_shares(
    api: Any, register: Any, accounts: dict[str, Any], folks: dict[str, Any]
) -> None:
    created = register(
        nickname="Joint",
        opening_balance=inr("0.00"),
        holders=[
            {"person_id": str(folks["owner"]), "legal_pct": "50", "responsibility_pct": "25"},
            {"person_id": str(folks["spouse"]), "legal_pct": "50", "responsibility_pct": "75"},
        ],
    ).json()
    post_entry(
        D(2026, 11, 5), [(accounts["expenses"], "D", "100.01"), (ledger_of(created), "C", "100.01")]
    )
    mine = api("/cash-flow/2026-11", scope=str(folks["owner"])).json()["expenses"]["amount"]
    hers = api("/cash-flow/2026-11", scope=str(folks["spouse"])).json()["expenses"]["amount"]
    whole = api("/cash-flow/2026-11").json()["expenses"]["amount"]
    assert Decimal(mine) + Decimal(hers) == Decimal(whole) == Decimal("100.01")
    legal = api("/cash-flow/2026-11", scope=str(folks["owner"]), basis="legal").json()["expenses"][
        "amount"
    ]
    assert Decimal(legal) > Decimal(mine)


def test_history_points_and_incomplete(api: Any, register: Any, accounts: dict[str, Any]) -> None:
    register(nickname="Old", open_date="2026-01-01", opening_balance=inr("100.00"))
    register(
        nickname="Late",
        institution_code="SBI",
        last4="2222",
        open_date="2026-09-01",
        opening_balance=inr("50.00"),
    )
    body = api("/history", **{"from": "2026-07-01"}).json()
    ends = [p["period_end"] for p in body["points"]]
    assert ends == ["2026-07-31", "2026-08-31", "2026-09-30", "2026-10-31", "2026-11-30"]
    july = body["points"][0]
    assert july["net_worth"]["amount"] == "100.00" and july["incomplete"]
    assert "Late" in july["incomplete_reason"]
    assert (
        body["points"][-1]["net_worth"]["amount"] == "150.00"
        and not body["points"][-1]["incomplete"]
    )
    assert api("/history", granularity="year").json()["points"][-1]["period_end"] == "2026-11-30"
    assert api("/history", granularity="day").status_code == 422
    assert api("/history", **{"from": "2026-12-01", "to": "2026-11-01"}).status_code == 422
    assert (
        api("/history", granularity="month", **{"from": "2000-01-01"}).json()["code"]
        == "range_too_long"
    )
    empty = api("/history", **{"from": "2020-01-01", "to": "2020-03-31"}).json()
    assert all(p["nothing_recorded"] and p["net_worth"] is None for p in empty["points"])


def test_explanation_sums_exactly(api: Any, register: Any, accounts: dict[str, Any]) -> None:
    created = register(
        nickname="HDFC", open_date="2026-01-01", opening_balance=inr("1000.00")
    ).json()
    bank = ledger_of(created)
    post_entry(
        D(2026, 11, 1), [(accounts["income"], "C", "500"), (bank, "D", "500")], kind="income"
    )
    post_entry(D(2026, 11, 3), [(accounts["expenses"], "D", "200"), (bank, "C", "200")])
    body = api("/history/explanation", period_start="2026-10-31", period_end="2026-11-30").json()
    assert body["change"]["amount"] == "300.00" and body["net_savings"]["amount"] == "300.00"
    assert (
        body["check"]["amount"] == "0.00" and body["other_changes"][-1]["cause"] == "not_explained"
    )
    assert body["other_changes"][-1]["amount"]["amount"] == "0.00"
    assert (
        api("/history/explanation", period_start="2026-11-30", period_end="2026-10-31").json()[
            "code"
        ]
        == "period_reversed"
    )
    assert (
        api("/history/explanation", period_start="2026-11-30", period_end="2026-12-31").json()[
            "code"
        ]
        == "future_period"
    )
    assert api("/history/explanation").status_code == 422
    same = api("/history/explanation", period_start="2026-11-30", period_end="2026-11-30").json()
    assert same["change"]["amount"] == "0.00"


def test_dashboard_composition_and_reproducibility(api: Any, register: Any, sources: Any) -> None:
    register(nickname="HDFC", opening_balance=inr("1000.00"))
    a, b = api("").json(), api("").json()
    a.pop("generated_at"), b.pop("generated_at")
    assert a == b
    assert a["scope"] == "household" and a["basis"] == "responsibility" and not a["is_past"]
    assert a["forecast"] == {
        "available": False,
        "reason": "no_forecast_yet",
        "projection": False,
    }
    assert "Mutual funds" in a["not_yet_tracked"] and "Bank accounts" not in a["not_yet_tracked"]
    assert a["balance_sheet"]["net_worth"]["amount"] == "1000.00"
    sources("forecast", FakeForecast(None))
    assert api("").json()["forecast"]["reason"] == "no_forecast_yet"
    sources(
        "forecast",
        FakeForecast(
            ForecastHeadline(
                Decimal("2000"), Decimal("900"), D(2027, 5, 30), D(2026, 11, 30), "/forecast"
            )
        ),
    )
    tile = api("/forecast-tile").json()
    assert tile["projection"] is True and tile["projected_net_worth"]["amount"] == "2000.00"
    assert tile["assumptions_link"] == "/forecast"


def test_past_date_hides_forecast_and_future_is_refused(api: Any, register: Any) -> None:
    register(nickname="HDFC", open_date="2026-01-01", opening_balance=inr("1000.00"))
    past = api("", as_of="2026-06-30").json()
    assert past["is_past"] and past["forecast"] is None
    assert past["as_of"] == "2026-06-30"
    r = api("", as_of="2027-01-01")
    assert r.status_code == 422 and r.json()["code"] == "future_as_of"
    assert api("", as_of="nonsense").status_code == 422
    assert api("/freshness", as_of="2026-06-30").json()["as_of"] == "2026-06-30"


def test_locked_period_is_marked(api: Any, register: Any) -> None:
    from pfm.ledger.infrastructure.models import Period

    register(nickname="HDFC", open_date="2026-01-01")
    Period.objects.create(month="2026-06", state="locked")
    assert api("", as_of="2026-06-30").json()["locked_through"] == "2026-06-30"
    assert api("", as_of="2026-05-31").json()["locked_through"] is None


def test_changed_since_viewed_after_a_back_dated_posting(
    api: Any, register: Any, accounts: dict[str, Any], fixed_clock: Any
) -> None:
    created = register(
        nickname="HDFC", open_date="2026-01-01", opening_balance=inr("100.00")
    ).json()
    first = api("", as_of="2026-10-31", mark_viewed="true").json()
    assert first["changed_since_viewed"] == []
    fixed_clock._at += dt.timedelta(hours=1)
    entry = post_entry(
        D(2026, 10, 15),
        [(accounts["expenses"], "D", "5"), (ledger_of(created), "C", "5")],
        posted_at=fixed_clock.now(),
    )
    second = api("", as_of="2026-10-31", mark_viewed="true").json()
    assert [c["entry_id"] for c in second["changed_since_viewed"]] == [str(entry.id)]
    assert api("", as_of="2026-10-31").json()["changed_since_viewed"] == []
    api("/history", mark_viewed="1")
    fixed_clock._at += dt.timedelta(hours=1)
    post_entry(
        D(2026, 9, 15),
        [(accounts["expenses"], "D", "1"), (ledger_of(created), "C", "1")],
        posted_at=fixed_clock.now(),
    )
    pts = api("/history", **{"from": "2026-08-01"}).json()["points"]
    assert [p["changed_since_viewed"] for p in pts] == [False, True, True, True]


def test_a_failing_contributor_shows_as_unavailable_not_zero(
    api: Any, register: Any, monkeypatch: Any
) -> None:
    from pfm.accounts.application import networth_adapter

    register(nickname="HDFC", opening_balance=inr("100.00"))

    def boom(self: Any, *a: Any) -> Any:
        raise RuntimeError("down")

    monkeypatch.setattr(networth_adapter.AccountsContributor, "positions", boom)
    body = api("/balance-sheet").json()
    assert body["unavailable_sources"] == ["accounts"] and not body["complete"]
    assert body["unknown_items"][0]["reason"]["code"] == "source_unavailable"
    assert body["assets_total"]["amount"] == "0.00"


def test_staleness_setting_is_owner_only_audited_and_used(
    api: Any, register: Any, owner_client: Any, member: Any
) -> None:
    from pfm.audit.infrastructure.models import AuditRecord

    assert api("/settings").json() == {"stale_after_days": 35}
    patch = lambda c, body: c.patch("/api/v1/dashboard/settings", body, format="json")  # noqa: E731
    assert patch(owner_client, {"stale_after_days": 60}).json() == {"stale_after_days": 60}
    assert api("/freshness").json()["stale_after_days"] == 60
    assert (
        patch(owner_client, {"stale_after_days": 61}).status_code == 200
    )  # an update, not a second row
    assert patch(owner_client, {"stale_after_days": 0}).status_code == 422
    assert patch(owner_client, {"stale_after_days": "7"}).status_code == 422
    assert patch(owner_client, {"stale_after_days": True}).status_code == 422
    assert patch(owner_client, {}).status_code == 422
    assert patch(member[0], {"stale_after_days": 10}).status_code == 403
    assert AuditRecord.objects.filter(action="dashboard.settings_changed").count() == 2


def test_person_scope_edge_cases_and_categorised_rows(
    api: Any, register: Any, accounts: dict[str, Any], folks: dict[str, Any]
) -> None:
    from pfm.ledger.infrastructure.models import Category, CategoryTag

    created = register(nickname="Mine", opening_balance=inr("0.00")).json()
    bank = ledger_of(created)
    entry = post_entry(D(2026, 11, 5), [(accounts["expenses"], "D", "50"), (bank, "C", "50")])
    post_entry(D(2026, 11, 6), [(accounts["expenses"], "D", "7"), (accounts["equity"], "C", "7")])
    category = Category.objects.filter(kind="expense", is_uncategorised=False).first()
    line = entry.lines.get(ledger_account=accounts["expenses"])
    CategoryTag.objects.create(
        line=line,
        version=1,
        category=category,
        source="owner",
        recorded_at=dt.datetime.now(dt.UTC),
        recorded_by="t",
    )
    spouse = api("/cash-flow/2026-11", scope=str(folks["spouse"])).json()  # holds nothing
    assert spouse["expenses"]["amount"] == "0.00"
    mine = api("/cash-flow/2026-11", scope=str(folks["owner"])).json()
    assert mine["expenses"]["amount"] == "50.00"  # the 7 has no cash-side account: nobody's own
    assert mine["includes_uncategorised"]["amount"] == "0.00" and mine["triage_link"] is None
    assert api("/cash-flow/2026-11").json()["expenses"]["amount"] == "57.00"


def test_cash_change_is_unknown_when_a_source_fails_and_explanation_with_flows(
    api: Any, register: Any, accounts: dict[str, Any], sources: Any, monkeypatch: Any
) -> None:
    from pfm.accounts.application import networth_adapter

    created = register(
        nickname="HDFC", open_date="2026-01-01", opening_balance=inr("1000.00")
    ).json()
    sources(
        "investment_flows", FakeFlows([InvestmentFlow("2026-11", Decimal("100"), Decimal("30"))])
    )
    sources(
        "payroll",
        FakePayroll(
            [
                PayrollMonth(
                    "2026-11", Decimal("10"), Decimal("10"), Decimal("0"), Decimal("0"), None, "s"
                )
            ]
        ),
    )
    post_entry(
        D(2026, 11, 3), [(accounts["expenses"], "D", "200"), (ledger_of(created), "C", "200")]
    )
    body = api("/history/explanation", period_start="2026-10-31", period_end="2026-11-30").json()
    assert body["investment_flows_known"] is True and body["check"]["amount"] == "0.00"
    assert body["net_savings"]["amount"] == "-180.00"  # -200 spent, +20 counted contributions

    def down(self: Any, *a: Any) -> Any:
        raise RuntimeError("down")

    monkeypatch.setattr(networth_adapter.AccountsContributor, "positions", down)
    month = api("/cash-flow/2026-11").json()
    assert month["where_it_went"]["change_in_cash"] is None


def test_tile_says_not_built_when_no_module_registers_a_forecast(
    api: Any, register: Any, sources: Any
) -> None:
    from pfm.common import registry

    register(nickname="HDFC", opening_balance=inr("1000.00"))
    registry._sources.pop("forecast", None)
    assert api("").json()["forecast"] == {
        "available": False,
        "reason": "forecast_not_built",
        "projection": False,
    }

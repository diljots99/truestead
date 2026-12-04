# ruff: noqa: F811
"""The remaining edges: refusals, empty sources and defensive branches of each layer."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.audit.application.services import AuditActor
from pfm.common.money import Money
from pfm.forecast.application import accuracy, planning, ports, runs
from pfm.forecast.application import settings as settings_service
from pfm.forecast.application.errors import Invalid
from pfm.forecast.infrastructure.adapters import ledger, networth, obligations
from pfm.identity.application.membership import actor_for
from pfm.ledger.application import recurring
from tests.integration.accounts.conftest import inr, payload, post
from tests.integration.forecast.conftest import MAIN, SECOND, TODAY, planned
from tests.integration.forecast.test_api_flow import BASE, key, refresh
from tests.integration.obligations.conftest import bank, folks, new_obligation  # noqa: F401
from tests.support import forecast_fakes as fakes

pytestmark = pytest.mark.django_db


def test_null_adapters_say_nothing() -> None:
    assert ports.NullItems("x").items(TODAY, TODAY, []) == [] and not ports.NullItems("x").available
    assert ports.NullSpend().entries(TODAY, 6) == []
    assert ports.NullCandidates().income_candidates() == []
    worth = ports.NullWorth()
    assert (worth.net_worth(TODAY), worth.savings_ytd(TODAY), worth.loan_outstanding(TODAY)) == (
        None, None, None,
    )  # fmt: skip
    nul = ports.NullActuals()
    assert nul.total_balance([], TODAY) is None and nul.closed([], TODAY) == []
    assert nul.entries([], TODAY, TODAY) == []
    alerts = ports.NullAlerts()
    assert alerts.raise_low_balance("a", TODAY, "negative") is None
    assert alerts.clear_low_balance("x") is None
    with pytest.raises(Exception, match="not connected"):
        ports.NullLedgerWrite().create_recurring_income("n", "a", Decimal(1), 1, TODAY)


def test_no_ports_registered() -> None:
    ports.set_ports(None)
    saved = ports._factory
    ports.set_factory(None)
    try:
        with pytest.raises(RuntimeError):
            ports.get()
    finally:
        ports.set_factory(saved)


def test_unknown_setting() -> None:
    with pytest.raises(Invalid):
        settings_service.update({"zzz": 1}, AuditActor("user", "u", "api", ""))


def test_api_refusals(owner_client: APIClient, shortfall: Any) -> None:
    assert owner_client.get(f"{BASE}/runs/{uuid.uuid4()}").status_code == 404
    refresh(owner_client)
    sid = owner_client.post(f"{BASE}/scenarios", {"name": "A"}, format="json", **key()).json()["id"]
    before = owner_client.get(f"{BASE}/scenarios/{sid}").json()
    assert before["overrides"] == []
    body = {"kind": "pause_source", "source_ref": "obligation:rent"}
    missing = owner_client.post(f"{BASE}/scenarios/{sid}/overrides", body, format="json", **key())
    assert missing.status_code == 400
    ok = {**body, "from_date": "2026-12-01"}
    assert (
        owner_client.post(
            f"{BASE}/scenarios/{sid}/overrides", ok, format="json", **key()
        ).status_code
        == 201
    )
    shortfall.accounts.hidden = {MAIN}
    comparison = owner_client.get(f"{BASE}/scenarios/{sid}/comparison").json()
    assert comparison["horizons"] == [] and comparison["series"] == []


def test_a_scenario_before_any_run(owner_client: APIClient, shortfall: Any) -> None:
    sid = owner_client.post(f"{BASE}/scenarios", {"name": "A"}, format="json", **key()).json()["id"]
    assert owner_client.get(f"{BASE}/scenarios/{sid}").json()["overrides"] == []


def test_confirm_a_proposal_as_found(owner_client: APIClient, shortfall: Any) -> None:
    shortfall.candidates = fakes.FakeCandidates(
        [
            ports.IncomeCandidate(
                "c", MAIN, Decimal(50000), Decimal(49000), Decimal(51000), 3, ("a", "b", "c")
            )
        ]
    )
    shortfall.ledger_write = fakes.FakeLedgerWrite()
    found = owner_client.get(f"{BASE}/income-proposals").json()["results"][0]
    done = owner_client.post(
        f"{BASE}/income-proposals/{found['id']}/confirm", {}, format="json", **key()
    )
    assert done.json()["state"] == "confirmed"
    assert shortfall.ledger_write.created[0][0] == "Salary"
    assert planning.proposal_json(planning.models.IncomeProposal.objects.get())["kind"] == "salary"


def test_a_checkpoint_needs_a_target_day(shortfall: Any) -> None:
    run = runs.compute("manual")
    run.as_of_date = TODAY + dt.timedelta(days=500)
    assert accuracy.record_checkpoint(run) is None


def test_a_failed_checkpoint_makes_no_record(shortfall: Any) -> None:
    shortfall.sources[0].items = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down"))
    assert accuracy.make_checkpoint() is None


def test_a_flag_never_alerted_clears_quietly(owner_client: APIClient, shortfall: Any) -> None:
    far = planned(dt.date(2027, 3, 10), MAIN, "out", 900000, "obligation:far")
    shortfall.sources[0]._items[:] = [far]
    refresh(owner_client)
    assert shortfall.alerts.raised == []
    shortfall.sources[0]._items.clear()
    refresh(owner_client)
    assert shortfall.alerts.cleared == []
    assert owner_client.get(f"{BASE}/flags?state=cleared").json()["results"]


def test_a_planned_item_on_an_untracked_account_is_left_out(
    owner_client: APIClient, shortfall: Any
) -> None:
    body = {
        "name": "Trip", "direction": "out", "account_id": SECOND, "amount": "5000",
        "recurrence": "one_off", "first_date": "2026-12-15",
    }  # fmt: skip
    assert (
        owner_client.post(f"{BASE}/planned-items", body, format="json", **key()).status_code == 201
    )
    from dataclasses import replace

    untracked = [
        a if a.id != SECOND else replace(a, balance=None) for a in shortfall.accounts._accounts
    ]
    shortfall.accounts._accounts[:] = untracked
    run = runs.compute("manual")
    assert not any(i.label == "Trip" for i in runs.replay(run).items)


def test_everyday_estimate_without_card_history(owner_client: APIClient, shortfall: Any) -> None:
    refresh(owner_client)
    assert owner_client.get(f"{BASE}/spending-estimates").json()["estimates"] == []


# ---------------------------------------------------------------------------- real adapters


def test_adapters_without_an_owner(monkeypatch: Any, household: Any) -> None:
    monkeypatch.setattr(ledger, "owner_actor", lambda: None)
    assert ledger.LedgerIncome().items(TODAY, TODAY, []) == []
    monkeypatch.setattr(networth, "owner_actor", lambda: None)
    assert networth.Worth().net_worth(TODAY) is None
    assert networth.Worth().savings_ytd(TODAY) is None
    monkeypatch.setattr(obligations, "owner_actor", lambda: None)
    assert obligations.Obligations().items(TODAY, TODAY, []) == []


def test_income_that_is_not_a_plain_credit_is_skipped(
    owner_client: APIClient, folks: Any, bank: Any, household: Any, accounts: Any
) -> None:
    actor = actor_for(household["owner"].pk)
    audit = AuditActor("system", "t", "system", "")
    expense = recurring.RecurringRequest(
        name="Gym",
        kind="expense",
        currency="INR",
        frequency="monthly",
        start_date=TODAY,
        amount=Money(Decimal(500)),
        from_account_id=uuid.UUID(bank["ledger_account_id"]),
        anchor_day=5,
    )
    recurring.create(expense, actor, audit)
    elsewhere = recurring.RecurringRequest(
        name="Gift",
        kind="income",
        currency="INR",
        frequency="monthly",
        start_date=TODAY,
        amount=Money(Decimal(500)),
        to_account_id=accounts["hdfc"].id,
        anchor_day=5,
    )
    recurring.create(elsewhere, actor, audit)  # a ledger account no financial account stands for
    assert ledger.LedgerIncome().items(TODAY, D2027, []) == []


D2027 = dt.date(2027, 2, 28)


def test_card_accounts_are_not_liquid(owner_client: APIClient, folks: Any, bank: Any) -> None:
    from pfm.forecast.infrastructure.adapters import accounts

    card = post(
        owner_client,
        "/financial-accounts",
        payload(
            folks,
            type="credit_card",
            nickname="Card",
            last4="9999",
            opening_balance=inr("0.00"),
            credit_limit=inr("100000.00"),
        ),
    )
    assert card.status_code == 201, card.json()
    assert [a.name for a in accounts.Accounts().accounts(None, TODAY)] == ["HDFC Savings"]


def test_a_bill_with_only_a_recent_range(
    owner_client: APIClient, folks: Any, bank: Any, monkeypatch: Any
) -> None:
    new_obligation(owner_client, folks, "Water", terms={"paying_account_id": bank["id"]})
    real = obligations.read_model.summaries

    def ranged(occurrences: Any, today: Any) -> Any:
        rows = real(occurrences, today)
        for row in rows:
            row["remainder"] = None
            row["amount"] = None
            row["recent_range"] = {"low": inr("100.00"), "high": inr("300.00")}
        return rows

    monkeypatch.setattr(obligations.read_model, "summaries", ranged)
    found = obligations.Obligations().items(TODAY, D2027, [_state(bank["id"])])
    assert found and found[0].exactness == "estimated"
    assert (found[0].low, found[0].amount, found[0].high) == (
        Decimal("100.00"), Decimal("200.00"), Decimal("300.00"),
    )  # fmt: skip


def _state(account_id: str) -> Any:
    from tests.support.forecast_builders import acct

    return acct(account_id, 1000)

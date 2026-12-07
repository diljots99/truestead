# ruff: noqa: F811
"""Real adapters over deposits, loans, card plans, ledger flows and entries."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest

from pfm.cards.application import public as cards_public
from pfm.goals.application import ports as p
from pfm.goals.domain.types import Tier
from pfm.goals.infrastructure.adapters import (
    accounts as accounts_mod,
)
from pfm.goals.infrastructure.adapters import (
    default_ports,
    flows,
    holdings,
    spending,
    tiers,
)
from pfm.ledger.infrastructure.models import LedgerAccount
from tests.integration.accounts.conftest import folks, inr, post, register, sole  # noqa: F401
from tests.integration.accounts.test_us5_deposits import open_fd, savings  # noqa: F401
from tests.integration.loans.conftest import actor, audit, bank, make_loan  # noqa: F401
from tests.support.networth import post_entry

pytestmark = pytest.mark.django_db
DAY = dt.date(2026, 11, 30)


@pytest.fixture(autouse=True)
def real_ports() -> Any:
    p.bind(None)
    yield
    p.bind(None)


def test_deposit_contract_rate_and_tier(
    owner_client: Any, folks: Any, savings: Any, household: Any
) -> None:
    fd = open_fd(owner_client, folks, savings)
    assert fd.status_code == 201, fd.json()
    fid = uuid.UUID(fd.json()["account"]["id"])
    ports = default_ports()
    value = ports.accounts.values([fid], DAY, "responsibility")
    assert isinstance(value, dict)
    assert value[fid].contractual_rate == Decimal("0.07") and value[fid].maturity_date
    got = ports.tiers.tiers([("account", fid)], DAY)
    assert isinstance(got, dict) and got[("account", fid)] is Tier.ACCESSIBLE_WITH_NOTICE
    sav = uuid.UUID(savings["id"])
    cash = ports.tiers.tiers([("account", sav)], DAY)
    assert isinstance(cash, dict) and cash[("account", sav)] is Tier.AVAILABLE_NOW


def test_gone_account_that_still_exists_and_unreadable(
    register: Any, household: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    acct = register(nickname="Alive", opening_balance=inr("1.00")).json()
    aid = uuid.UUID(acct["id"])
    adapter = accounts_mod.AccountsAdapter()
    assert adapter._gone(aid, DAY).state == "live"
    assert adapter._gone(uuid.uuid4(), DAY).state == "closed"
    monkeypatch.setattr(accounts_mod, "owner_actor", lambda: None)
    assert adapter._gone(aid, DAY).label == "Closed account"


def test_adapters_without_an_owner(monkeypatch: pytest.MonkeyPatch, household: Any) -> None:
    for module in (accounts_mod, flows, holdings, spending, tiers):
        monkeypatch.setattr(module, "owner_actor", lambda: None)
    ref = uuid.uuid4()
    assert isinstance(holdings.HoldingsAdapter().values([ref], DAY, "legal"), p.Unavailable)
    assert isinstance(flows.LedgerFlows().account_flows([ref], ["2026-10"]), p.Unavailable)
    assert isinstance(spending.SpendingAverage().monthly_average(6, DAY), p.Unavailable)
    assert isinstance(spending.NetWorthSavings().monthly_averages(DAY), p.Unavailable)
    assert isinstance(spending.LoanAndCardEmis().current_monthly_total(DAY), p.Unavailable)
    assert tiers.KindTiers().tiers([("holding", ref)], DAY) == {("holding", ref): Tier.NONE}


def test_ledger_flows_split_interest_from_contributions(register: Any, household: Any) -> None:
    acct = register(nickname="Flows", opening_balance=inr("1000.00")).json()
    ledger = LedgerAccount.objects.get(id=acct["ledger_account_id"])
    income = LedgerAccount.objects.get(code="SYS-HOUSEHOLD-INCOME")
    expenses = LedgerAccount.objects.get(code="SYS-HOUSEHOLD-EXPENSES")
    post_entry(dt.date(2026, 10, 3), [(ledger, "D", "100"), (income, "C", "100")], kind="income",
               description="Savings interest credit")  # fmt: skip
    post_entry(dt.date(2026, 10, 9), [(ledger, "D", "50"), (income, "C", "50")], kind="income",
               description="Salary")  # fmt: skip
    post_entry(dt.date(2026, 10, 12), [(expenses, "D", "20"), (ledger, "C", "20")],
               description="Groceries")  # fmt: skip
    post_entry(dt.date(2026, 5, 12), [(expenses, "D", "999"), (ledger, "C", "999")])
    aid = uuid.UUID(acct["id"])
    result = default_ports().flows.account_flows([aid], ["2026-10", "2026-11"])
    assert isinstance(result, dict)
    october = result[aid]["2026-10"]
    assert october.growth == Decimal("100") and october.contribution == Decimal("30")


def test_entry_lookup_returns_expenses_only(register: Any, household: Any) -> None:
    acct = register(nickname="Pay", opening_balance=inr("1000.00")).json()
    ledger = LedgerAccount.objects.get(id=acct["ledger_account_id"])
    expenses = LedgerAccount.objects.get(code="SYS-HOUSEHOLD-EXPENSES")
    income = LedgerAccount.objects.get(code="SYS-HOUSEHOLD-INCOME")
    spend = post_entry(dt.date(2026, 11, 2), [(expenses, "D", "70"), (ledger, "C", "70")])
    earn = post_entry(dt.date(2026, 11, 3), [(ledger, "D", "5"), (income, "C", "5")], kind="income")
    found = default_ports().entries.get_expenses([spend.id, earn.id, uuid.uuid4()])
    assert set(found) == {spend.id} and found[spend.id].amount == Decimal("70")


def test_loan_and_card_emis(
    make_loan: Any, household: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_loan()
    adapter = spending.LoanAndCardEmis()
    assert adapter.current_monthly_total(DAY) == Decimal("32500.00")
    assert adapter.current_monthly_total(dt.date(2026, 3, 1)) == Decimal(0)  # not started yet
    plan = SimpleNamespace(account_id=uuid.uuid4(), instalment_amount=Decimal("100"))
    monkeypatch.setattr(
        spending.card_port, "list_cards", lambda actor: [SimpleNamespace(id=plan.account_id)]
    )
    monkeypatch.setattr(cards_public, "list_emi_plans", lambda state=None: [plan])
    assert adapter.current_monthly_total(DAY) == Decimal("32600.00")
    plan.instalment_amount = None
    unknown = adapter.current_monthly_total(DAY)
    assert isinstance(unknown, p.Unavailable) and unknown.reason == "instalment_not_recorded"
    other = SimpleNamespace(account_id=uuid.uuid4(), instalment_amount=Decimal("1"))
    monkeypatch.setattr(cards_public, "list_emi_plans", lambda state=None: [other])
    assert adapter.current_monthly_total(DAY) == Decimal("32500.00")


def test_loan_without_recorded_instalment(
    make_loan: Any, household: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_loan()
    monkeypatch.setattr(spending.core, "term_on", lambda loan, day: None)
    result = spending.LoanAndCardEmis().current_monthly_total(DAY)
    assert isinstance(result, p.Unavailable) and result.reason == "instalment_not_recorded"


def test_holding_tiers_pledged_and_liquid(household: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    ids = [uuid.uuid4() for _ in range(3)]
    rows = [
        {"id": str(ids[0]), "kind": "mutual_fund", "pledged": True},
        {"id": str(ids[1]), "kind": "liquid_fund", "pledged": False},
        {"id": str(ids[2]), "kind": "ppf"},
    ]
    monkeypatch.setattr(tiers.public, "holding_valuations", lambda actor, day: {"holdings": rows})
    got = tiers.KindTiers().tiers([("holding", i) for i in ids], DAY)
    assert got == {
        ("holding", ids[0]): Tier.LOCKED,
        ("holding", ids[1]): Tier.ACCESSIBLE_WITH_NOTICE,
        ("holding", ids[2]): Tier.LOCKED,
    }


def test_remaining_adapter_branches(
    register: Any, household: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pfm.common.networth_contract import Kind

    # entries: no owner at all
    from pfm.goals.infrastructure.adapters import entries

    monkeypatch.setattr(entries, "owner_actor", lambda: None)
    assert entries.EntryLookup().get_expenses([uuid.uuid4()]) == {}
    # flows: an entry in a month that was not asked for is skipped
    acct = register(nickname="Gap", opening_balance=inr("1000.00")).json()
    ledger = LedgerAccount.objects.get(id=acct["ledger_account_id"])
    expenses = LedgerAccount.objects.get(code="SYS-HOUSEHOLD-EXPENSES")
    post_entry(dt.date(2026, 10, 12), [(expenses, "D", "20"), (ledger, "C", "20")])
    aid = uuid.UUID(acct["id"])
    got = flows.LedgerFlows().account_flows([aid], ["2026-09", "2026-11"])
    assert isinstance(got, dict) and set(got[aid]) == {"2026-09", "2026-11"}
    # spending with no months at all is Unknown
    none = spending.SpendingAverage().monthly_average(0, DAY)
    assert isinstance(none, p.Unavailable) and none.reason == "no_history"
    # a kind that is neither immediate nor notice
    other = next(k for k in Kind if k not in tiers._IMMEDIATE | tiers._NOTICE)
    item = SimpleNamespace(item_id=aid, kind=other)
    monkeypatch.setattr(
        tiers.AccountsContributor, "positions", lambda self, days, a, b: {days[0]: [item]}
    )
    assert tiers.KindTiers().tiers([("account", aid)], DAY) == {("account", aid): Tier.NONE}


def test_holdings_value_edges(household: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    a, b = uuid.uuid4(), uuid.uuid4()
    base = {
        "display_name": "H", "last4": None, "value_date": None, "value_status": "Derived",
        "cost_inr": None, "cost": None, "asset_class": "equity", "state": "active",
        "value": {"amount": "10", "currency": "USD"}, "value_inr": None, "currency": "USD",
    }  # fmt: skip
    rows = [{**base, "id": str(a)}, {**base, "id": str(b)}]
    monkeypatch.setattr(
        holdings.public, "holding_valuations", lambda actor, day: {"holdings": rows}
    )
    monkeypatch.setattr(holdings.public, "report_holdings", lambda: [])
    got = holdings.HoldingsAdapter().values([a], DAY, "legal")
    assert isinstance(got, dict) and set(got) == {a}
    assert got[a].value_inr is None and got[a].unknown_reason == "no_published_price"


def test_loan_that_is_not_an_emi_loan_is_skipped(
    make_loan: Any, household: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_loan()
    real = spending.loan_list.rows

    def rows(actor: Any, basis: str, day: dt.date) -> Any:
        for row in real(actor, basis, day):
            row.loan.repayment_pattern = "bullet"
            yield row

    monkeypatch.setattr(spending.loan_list, "rows", rows)
    assert spending.LoanAndCardEmis().current_monthly_total(DAY) == Decimal(0)

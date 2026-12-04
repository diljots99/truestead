"""The real adapters over net worth, loans and cards, and the stubs for providers not built yet."""

# ruff: noqa: F811

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.common.networth_contract import (
    FactStatus,
    Kind,
    Side,
    SourceRef,
    UnknownReason,
    ValuedItem,
)
from pfm.health.application import ports as p
from pfm.health.domain.types import Reason, Unknown
from pfm.health.infrastructure import adapters
from pfm.health.infrastructure.adapters import stubs
from pfm.health.infrastructure.adapters.cards import CardsUtilisation
from pfm.health.infrastructure.adapters.debt import LoanAndCardEmis
from pfm.health.infrastructure.adapters.networth import (
    NetWorthAssets,
    NetWorthCashFlow,
    NetWorthFreshness,
    NetWorthLiquidity,
)
from pfm.identity.application.membership import actor_for
from pfm.loans.application.register import TermInput
from pfm.loans.infrastructure.models import Loan
from tests.integration.accounts.conftest import inr, register  # noqa: F401
from tests.integration.cards.conftest import call, make_card
from tests.integration.loans.conftest import actor, audit, bank, folks, make_loan  # noqa: F401
from tests.support.networth import post_entry

pytestmark = pytest.mark.django_db
D, DAY = Decimal, dt.date
MONTHS = ["2026-09", "2026-10", "2026-11"]


def query(household: Any, person: uuid.UUID | None = None, as_of: dt.date | None = None) -> p.Query:
    as_of = as_of or DAY(2026, 11, 30)
    me = actor_for(household["owner"].pk)
    return p.Query(
        person, "responsibility", as_of, DAY(2026, 11, 30), True, me.person_id, me.user_id
    )


def item(kind: Kind, value: str | None, **kw: Any) -> ValuedItem:
    asset = kind not in (Kind.HOME_LOAN,)
    return ValuedItem(
        item_id=uuid.uuid4(),
        source=SourceRef("test", "x", "1"),
        side=Side.ASSET if asset else Side.LIABILITY,
        kind=kind,
        label=kind.value,
        value_inr=None if value is None else D(value),
        unknown_reason=None if value is not None else UnknownReason.NO_PUBLISHED_PRICE,
        fact_status=FactStatus.DERIVED if value is not None else FactStatus.UNKNOWN,
        **kw,
    )


@pytest.fixture
def crafted(monkeypatch: pytest.MonkeyPatch) -> Any:
    from pfm.networth.application import balance_sheet
    from pfm.networth.application.collect import Collected

    def use(items: list[ValuedItem], unavailable: list[str] | None = None) -> None:
        got = Collected({DAY(2026, 11, 30): items}, unavailable or [], {Kind.BANK_ACCOUNT})
        monkeypatch.setattr(balance_sheet, "collected_for", lambda ctx, collected=None: got)

    return use


def test_cash_flow_comes_from_the_dashboard(
    household: Any, accounts: dict[str, Any], register: Any
) -> None:
    created = register(nickname="HDFC", opening_balance=inr("1000.00")).json()
    from tests.integration.networth.test_dashboard_api import ledger_of

    bank_ledger = ledger_of(created)
    for month in (9, 10, 11):
        post_entry(
            DAY(2026, month, 2),
            [(accounts["income"], "C", "100000"), (bank_ledger, "D", "100000")],
            kind="income",
        )
        post_entry(
            DAY(2026, month, 5), [(accounts["expenses"], "D", "60000"), (bank_ledger, "C", "60000")]
        )
    flows = NetWorthCashFlow().monthly(query(household), MONTHS)
    assert isinstance(flows, list)
    assert [(f.month, f.income, f.expenses) for f in flows] == [
        (m, D(100000), D(60000)) for m in MONTHS
    ]
    tiers = NetWorthLiquidity().tiers(query(household))
    assert (
        isinstance(tiers, p.Tiers) and tiers.available == D("121000") and tiers.unvalued_items == 0
    )
    assets = NetWorthAssets().totals(query(household))
    assert (
        isinstance(assets, p.Assets)
        and assets.investments == 0
        and assets.total_assets >= D("121000")
    )
    [account] = NetWorthFreshness().stale_accounts(query(household))  # no statement yet
    assert account.last_reconciled is None


def test_liquidity_and_assets_read_unvalued_and_held_by_other_items(
    household: Any, crafted: Any
) -> None:
    crafted(
        [
            item(Kind.BANK_ACCOUNT, "1000"),
            item(Kind.FIXED_DEPOSIT, None, held_in_other_name=True),
            item(Kind.STOCK, "5000"),
            item(Kind.STOCK, None),
            item(Kind.HOME_LOAN, "9999"),
        ]
    )
    tiers = NetWorthLiquidity().tiers(query(household))
    assert isinstance(tiers, p.Tiers)
    assert (
        tiers.available,
        tiers.accessible_with_notice,
        tiers.unvalued_items,
        tiers.held_by_other,
    ) == (D(1000), D(0), 1, True)
    assets = NetWorthAssets().totals(query(household))
    assert isinstance(assets, p.Assets)
    assert (assets.total_assets, assets.investments, assets.unvalued_investments) == (
        D(6000),
        D(5000),
        1,
    )
    assert assets.held_by_other and assets.uncovered_types


def test_a_failing_contributor_is_unknown_not_zero(household: Any, crafted: Any) -> None:
    crafted([], ["investments"])
    assert NetWorthLiquidity().tiers(query(household)) == Unknown(Reason.PROVIDER_NOT_AVAILABLE)
    assert NetWorthAssets().totals(query(household)) == Unknown(Reason.PROVIDER_NOT_AVAILABLE)


def test_stale_accounts_are_named(household: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from pfm.networth.application import freshness
    from pfm.networth.domain import freshness as rules

    stale = rules.StaleAccount(
        str(uuid.uuid4()), "Old account", DAY(2026, 9, 1), "no_recent_statement", ""
    )
    monkeypatch.setattr(
        freshness,
        "compute",
        lambda ctx, collected=None: (rules.Freshness(DAY(2026, 11, 30), None, [stale], 35), 0),
    )
    [found] = NetWorthFreshness().stale_accounts(query(household))
    assert (found.name, found.last_reconciled) == ("Old account", DAY(2026, 9, 1))


def test_loan_emis_by_month_and_for_a_member(
    household: Any, folks: Any, make_loan: Any, owner_client: Any
) -> None:
    make_loan()
    emis = LoanAndCardEmis().emis(query(household), MONTHS)
    assert isinstance(emis, p.Emis)
    assert emis.due_by_month == {m: D("32500.00") for m in MONTHS} and emis.current_monthly == D(
        "32500.00"
    )
    assert emis.unknown_loans == 0 and not emis.held_by_other
    mine = LoanAndCardEmis().emis(query(household, folks["owner"]), MONTHS)
    assert isinstance(mine, p.Emis) and mine.current_monthly == D("32500.00")
    spouse = LoanAndCardEmis().emis(query(household, folks["spouse"]), MONTHS)
    assert (
        isinstance(spouse, p.Emis) and spouse.current_monthly == 0
    )  # the loan is not visible to them


def test_loan_edges(household: Any, make_loan: Any) -> None:
    first = make_loan(nickname="Closed one", last4="1111")
    second = make_loan(nickname="Ended", last4="2222")
    third = make_loan(nickname="Starts later", last4="3333", start_date=DAY(2026, 12, 1))
    fourth = make_loan(
        nickname="No instalment",
        last4="4444",
        terms=TermInput(DAY(2026, 4, 1), fixed_rate=D("12"), emi_amount=None, tenure_months=96),
    )
    Loan.objects.filter(id=first[0].id if isinstance(first, tuple) else first.loan.id).update(
        lifecycle="closed"
    )
    Loan.objects.filter(id=second[0].id if isinstance(second, tuple) else second.loan.id).update(
        maturity_date=DAY(2026, 9, 15)
    )
    emis = LoanAndCardEmis().emis(query(household), MONTHS)
    assert isinstance(emis, p.Emis) and emis.unknown_loans == 1
    assert emis.due_by_month["2026-09"] == D("32500.00") and emis.due_by_month["2026-10"] == 0
    assert third and fourth


def test_card_emi_plans_and_utilisation(household: Any, owner_client: Any, folks: Any) -> None:
    card = make_card(owner_client, folks, limit="100000.00")
    url = f"/cards/{card['id']}/emi-plans"
    body = {
        "principal": {"amount": "12000.00", "currency": "INR"},
        "start_date": "2026-10-01",
        "annual_rate": "12",
        "tenure_months": 6,
    }
    assert call(owner_client, "post", url, body).status_code == 201
    emis = LoanAndCardEmis().emis(query(household), MONTHS)
    assert isinstance(emis, p.Emis) and emis.current_monthly > 0 and emis.unknown_loans == 0
    assert (
        call(
            owner_client,
            "post",
            url,
            {"principal": {"amount": "1000.00", "currency": "INR"}, "start_date": "2026-10-01"},
        ).status_code
        == 201
    )
    assert LoanAndCardEmis().emis(query(household), MONTHS).unknown_loans == 1  # type: ignore[union-attr]
    hidden = LoanAndCardEmis().emis(query(household, folks["spouse"]), MONTHS)
    assert isinstance(hidden, p.Emis) and hidden.unknown_loans == 0 and hidden.current_monthly == 0
    util = CardsUtilisation().overall(query(household))
    assert isinstance(util, p.CardUtilisation) and util.limit == D("100000.00") and util.used > 0


def test_card_without_a_known_limit_is_unknown(
    household: Any, owner_client: Any, folks: Any
) -> None:
    assert CardsUtilisation().overall(query(household)) == Unknown(Reason.PROVIDER_NOT_AVAILABLE)
    make_card(owner_client, folks, limit=None)
    assert CardsUtilisation().overall(query(household)) == Unknown(Reason.PROVIDER_NOT_AVAILABLE)


def test_stubs_say_unknown_never_zero(household: Any) -> None:
    q = query(household)
    assert stubs.NoEssentialMarking().average(q) is None
    unknown = Unknown(Reason.PROVIDER_NOT_AVAILABLE)
    assert stubs.NoInsurance().cover(q) == unknown
    assert stubs.NoCreditScore().latest(q) == unknown
    assert stubs.NoGoals().progress(q) == unknown


def test_default_ports_are_bound_when_nothing_else_is(db: None) -> None:
    p.bind(None)
    ports = p.current()
    assert isinstance(ports.debt, LoanAndCardEmis) and isinstance(ports.assets, NetWorthAssets)
    assert adapters.default_ports().essential.__class__ is stubs.NoEssentialMarking

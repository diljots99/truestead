"""Shares, retirement, crypto helpers, returns on foreign holdings, reports and re-allocation."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

import pytest

from pfm.common.problems import Problem
from pfm.identity.infrastructure.models import Person
from pfm.investments.application import (
    errors,
    ports,
    reallocation,
    reports,
    retirement,
    returns,
    shares,
)
from pfm.investments.application import transactions as txns
from pfm.investments.infrastructure import crypto
from pfm.investments.infrastructure.models import RetirementAccount

D = dt.date
dec = Decimal
pytestmark = pytest.mark.django_db


def test_share_versions_validate_people_and_totals(actor, audit, make_holding, people):
    holding = make_holding()
    with pytest.raises(Problem):
        shares.add_version(actor, audit, holding, D(2024, 2, 1), [(uuid.uuid4(), dec(100), None)])
    gone = Person.objects.create(display_name="Gone", kind="other", relationship="other")
    gone.active = False
    gone.save()
    with pytest.raises(Problem):
        shares.add_version(actor, audit, holding, D(2024, 2, 1), [(gone.id, dec(100), None)])
    with pytest.raises(Problem):
        shares.add_version(
            actor, audit, holding, D(2020, 1, 1), [(people["owner"], dec(100), None)]
        )
    with pytest.raises(Problem):
        shares.add_version(actor, audit, holding, D(2024, 2, 1), [(people["owner"], dec(60), None)])
    shares.add_version(
        actor,
        audit,
        holding,
        D(2024, 2, 1),
        [(people["owner"], dec(50), None), (people["spouse"], dec(50), None)],
        "gift",
    )
    assert len(shares.shares_for(holding, D(2024, 3, 1))) == 2


def test_retirement_rules(actor, audit, make_holding):
    fund = make_holding()
    with pytest.raises(errors.InvalidHolding):
        retirement.create_account(audit, fund, scheme="ppf")
    ppf = make_holding(kind="ppf", instrument_id=None, display_name="PPF X")
    account = retirement.create_account(
        audit, ppf, scheme="ppf", opened_on=D(2015, 4, 1), maturity_or_vesting_date=D(2030, 3, 31)
    )
    assert account.maturity_or_vesting_date == D(2030, 3, 31)
    retirement.confirm_balance(audit, account, D(2024, 3, 31), dec("100"))
    retirement.confirm_balance(audit, account, D(2024, 1, 31), dec("90"))
    assert RetirementAccount.objects.get(id=account.id).last_statement_date == D(2024, 3, 31)
    epf = make_holding(kind="epf", instrument_id=None, display_name="EPF X")
    retirement.create_account(audit, epf, scheme="epf")
    out = retirement.summary(actor, D(2024, 4, 1))
    assert len(out["accounts"]) == 2


def test_identifier_cleaning_and_keyring(household):
    assert crypto.normalise("ab-12 34") == "AB1234"
    for bad in ("", "é€é€", "a b!", "abc"):
        with pytest.raises(ValueError):
            crypto.normalise(bad)
    with pytest.raises(LookupError):
        crypto.load_keyring(99)


def test_foreign_returns_and_reversed_flows(
    actor, audit, make_holding, make_instrument, buy, make_price
):
    inst = make_instrument(
        kind="foreign_stock", identifier_type="ticker", identifier="RET1", currency="USD"
    )
    held = make_holding(
        kind="foreign_stock_etf", instrument_id=inst.id, currency="USD", display_name="US"
    )
    first = buy(held, D(2023, 1, 1), "10", "100")
    txns.reverse(actor, audit, held, first, "oops")
    buy(held, D(2023, 1, 2), "10", "100")
    make_price(inst, D(2024, 1, 2), "120")
    as_of = D(2024, 1, 3)
    missing = returns.for_scope(actor, "portfolio", None, "all", as_of)
    assert missing["excluded"]

    class Rates:
        def rate_on(self, currency: str, on: dt.date) -> Decimal | None:
            return dec("80")

    keep = ports.fx_rates()
    ports.set_fx_rates(Rates())
    try:
        assert not returns.for_scope(actor, "portfolio", None, "all", as_of)["excluded"]
        one_year = returns.for_scope(actor, "portfolio", None, "1y", as_of)
        assert one_year["excluded"]  # no price a year earlier
    finally:
        ports.set_fx_rates(keep)
    inr = make_holding(display_name="Plain")
    with pytest.raises(returns.ReturnsError):
        returns.compute([held, inr], "all", as_of, basis="native")


def test_foreign_asset_statement_and_reallocation_edges(
    actor, audit, make_holding, make_instrument, buy, sell
):
    inst = make_instrument(
        kind="foreign_stock", identifier_type="ticker", identifier="FAS1", currency="USD"
    )
    held = make_holding(
        kind="foreign_stock_etf", instrument_id=inst.id, currency="USD", display_name="US2"
    )
    buy(held, D(2024, 4, 5), "1", "10")
    sell(held, D(2024, 5, 5), "1", "12", type="sale")
    rows = reports.foreign_asset_statement(2024)
    assert rows and rows[0]["currency"] == "USD"
    assert reallocation.apply(audit, held) is None
    plain = make_holding(display_name="Plain 2")
    buy(plain, D(2024, 1, 1), "10", "100")
    sell(plain, D(2024, 3, 1), "5", "150")
    buy(plain, D(2023, 6, 1), "10", "50")
    changes = reallocation.proposal(plain)
    assert reallocation.proposal_json(changes)[0]["sale_id"]

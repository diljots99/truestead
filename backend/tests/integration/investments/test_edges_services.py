"""Error paths and secondary branches of the application services."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest
from django.test import override_settings

from pfm.investments.application import (
    allocation,
    discrepancies,
    errors,
    holdings,
    identifiers,
    metals,
    ports,
    prices,
    public,
    stated_values,
)
from pfm.investments.infrastructure.models import BullionRate, Holding

D = dt.date
dec = Decimal
pytestmark = pytest.mark.django_db


def spec(people: dict[str, Any], **kw: Any) -> holdings.HoldingSpec:
    base: dict[str, Any] = {
        "kind": "mutual_fund",
        "display_name": "Edge",
        "shares": [(people["owner"], dec(100), None)],
        "effective_from": D(2024, 1, 1),
    }
    return holdings.HoldingSpec(**{**base, **kw})


def test_holding_creation_validation(actor, audit, people, fund, make_instrument):
    stock = make_instrument(kind="stock", identifier_type="nse_symbol", identifier="ABC")
    for bad in (
        spec(people, kind="nonsense", instrument_id=fund.id),
        spec(people, kind="ppf", instrument_id=fund.id),
        spec(people, instrument_id=uuid.uuid4()),
        spec(people, instrument_id=stock.id),
        spec(people, kind="p2p"),
        spec(people, kind="p2p", custom=holdings.CustomSpec("nonsense", "x")),
        spec(people, kind="other_manual", custom=holdings.CustomSpec("p2p_loan", "x")),
        spec(people, instrument_id=fund.id, currency="USD"),
        spec(people, instrument_id=fund.id, tier="tier1"),
        spec(people, instrument_id=fund.id, identifier="1234", identifier_kind="bogus"),
    ):
        with pytest.raises(errors.InvalidHolding):
            holdings.create_holding(actor, audit, bad)


def test_duplicate_folio_close_and_listing(actor, audit, people, fund, make_holding, buy):
    make_holding(identifier="55550001", identifier_kind="folio", display_name="A")
    with pytest.raises(errors.InvalidHolding):
        make_holding(identifier="55550001", identifier_kind="folio", display_name="B")
    holding = make_holding(display_name="C")
    buy(holding, D(2024, 1, 1), "1", "10")
    with pytest.raises(errors.InvalidHolding):
        holdings.close_holding(audit, holding, dec("1"))
    closed = holdings.close_holding(audit, holding, dec("0"))
    assert closed.state == "closed"
    assert len(holdings.transactions_of(closed)) == 1
    assert closed.id not in {h.id for h in holdings.visible_holdings(actor, include_closed=False)}
    with pytest.raises(errors.UnknownHolding):
        holdings.get_holding(actor, uuid.uuid4())


def test_identifier_rules(actor, audit, people, make_holding):
    holding = make_holding(identifier="77770001", identifier_kind="folio")
    with pytest.raises(errors.InvalidHolding):
        identifiers.protect_onto(holding, "x", "bogus")
    with pytest.raises(errors.InvalidHolding):
        identifiers.protect_onto(holding, "", "folio")
    from pfm.identity.application.membership import Actor

    stranger = Actor(user_id=0, role="member", person_id=people["spouse"])
    with pytest.raises(errors.NotAHolder):
        identifiers.reveal(stranger, audit, holding)
    with override_settings(REVEAL_RATE_LIMIT_PER_HOUR=1):
        identifiers.reveal(actor, audit, holding)
        with pytest.raises(errors.RateLimited):
            identifiers.reveal(actor, audit, holding)


def test_stated_value_validation(audit, make_holding):
    holding = make_holding()
    with pytest.raises(errors.InvalidTransaction):
        stated_values.record(audit, holding, D(2024, 1, 1), dec("1"), "rumour")
    with pytest.raises(errors.InvalidTransaction):
        stated_values.record(audit, holding, D(2024, 1, 1), dec("-1"), "statement")


def test_discrepancy_resolution_rules(audit, make_holding, buy):
    holding = make_holding()
    buy(holding, D(2024, 1, 1), "10", "10")
    row = discrepancies.open_if_different(audit, holding, D(2024, 2, 1), dec("12"), 3)
    again = discrepancies.open_if_different(audit, holding, D(2024, 2, 1), dec("12"), 3)
    assert again is not None and again.id == row.id
    with pytest.raises(Exception):  # noqa: B017
        discrepancies.resolve(audit, row, "bogus", None)
    with pytest.raises(Exception):  # noqa: B017
        discrepancies.resolve(audit, row, "dismissed_with_reason", " ")
    discrepancies.resolve(audit, row, "resolved_by_transaction", None)
    with pytest.raises(Exception):  # noqa: B017
        discrepancies.resolve(audit, row, "dismissed_with_reason", "x")
    assert discrepancies.get(row.id).status == "resolved_by_transaction"
    with pytest.raises(Exception):  # noqa: B017
        discrepancies.get(uuid.uuid4())


def test_allocation_helpers_and_target_clash(actor, audit, make_holding, buy, make_price, fund):
    holding = make_holding()
    buy(holding, D(2024, 1, 1), "10", "10")
    make_price(fund, D(2024, 6, 3), "10")
    allocation.set_target(audit, D(2024, 1, 1), {"equity": dec("100")})
    with pytest.raises(errors.InvalidHolding):
        allocation.set_target(audit, D(2024, 1, 1), {"equity": dec("100")})
    with pytest.raises(errors.InvalidHolding):
        allocation.set_target(audit, D(2024, 2, 1), {"equity": dec("50")})
    assert allocation.holding_uuid(str(holding.id)) == holding.id
    assert allocation.allocation_view(actor, D(2024, 6, 3))["classes"]


def test_ports_defaults():
    plan = ports.SipObligation(uuid.uuid4(), "x", dec("1"), 5)
    assert ports.NoOpObligations().sync_sip(plan) is None
    assert ports.NoOpObligations().status(uuid.uuid4()) is None
    assert ports.FakeLoans().loan_summary(uuid.uuid4()) is not None
    assert ports.NullFxRates().rate_on("INR", D(2024, 1, 1)) == dec(1)
    assert ports.NullFxRates().rate_on("USD", D(2024, 1, 1)) is None
    keep = ports.obligations()
    ports.set_obligations(keep)
    fx = ports.fx_rates()
    ports.set_fx_rates(fx)
    assert ports.fx_rates() is fx


def test_prices_reads_and_knowledge(fund, make_holding, make_price):
    from tests.integration.investments.conftest import owner_role

    make_holding()
    first = make_price(fund, D(2024, 6, 3), "10")
    assert prices.points_for(None, D(2024, 6, 4)) == []
    assert len(prices.points_for(fund.id, D(2024, 6, 4))) == 1
    before = first.fetched_at - dt.timedelta(days=1)
    assert prices.points_for(fund.id, D(2024, 6, 4), knowledge=before) == []
    assert prices.points_for(fund.id, D(2024, 6, 4), knowledge=first.fetched_at)
    assert [i.id for i in prices.held_instruments()] == [fund.id]
    with owner_role():
        BullionRate.objects.create(
            metal="gold",
            purity="22K",
            rate_date=D(2024, 6, 3),
            per_gram=dec("7000"),
            source="bullion_publisher",
            fetched_at=first.fetched_at,
        )
    rates, newest = prices.bullion_rates("gold", D(2024, 6, 4))
    assert rates == {"22K": dec("7000")} and newest == D(2024, 6, 3)
    other = prices.PriceRow(uuid.uuid4(), D(2024, 6, 4), dec("1"), "amfi")
    with owner_role():
        assert prices.store([other], first.fetched_at, dec("50")) == 0


def test_public_pledged_value(actor, audit, people):
    item = metals.create_item(
        actor,
        audit,
        metal="gold",
        description="Chain",
        weight_grams=dec("5"),
        purity="22K",
        holders=[(people["owner"], dec(100), None)],
        effective_from=D(2024, 1, 1),
    )
    loan = uuid.uuid4()
    metals.pledge(audit, item, loan, D(2024, 2, 1))
    rows = public.pledged_items_value(actor, loan, D(2024, 3, 1))
    assert len(rows) == 1 and Holding.objects.filter(id=item.holding_id).exists()

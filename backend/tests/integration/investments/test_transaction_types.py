"""Transaction types beyond buy and sell, validation, and reversal guards."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from pfm.investments.application import errors, holdings
from pfm.investments.application import transactions as txns
from pfm.investments.infrastructure.models import InvestmentTransaction

D = dt.date
dec = Decimal
pytestmark = pytest.mark.django_db


def rec(actor: Any, audit: Any, holding: Any, type_: str, day: dt.date, **kw: Any) -> Any:
    return txns.record(actor, audit, holding, txns.TxnInput(type_, day, **kw))


def test_dividend_reinvest_and_capital_repayment(actor, audit, make_holding, buy):
    holding = make_holding()
    buy(holding, D(2024, 1, 1), "10", "100")
    row = rec(
        actor,
        audit,
        holding,
        "dividend_reinvest",
        D(2024, 3, 1),
        quantity=dec("1"),
        gross_amount=dec("100"),
    )
    assert row.cash_leg_status == "not_applicable"
    rep = rec(
        actor,
        audit,
        holding,
        "distribution_capital_repayment",
        D(2024, 4, 1),
        gross_amount=dec("50"),
    )
    assert rep.cash_leg_status == "pending_match"
    assert txns.holding_position(holding).cost == dec("1050.0000")


def test_p2p_flows(actor, audit):
    # a P2P holding is a custom instrument
    from pfm.identity.infrastructure.models import Person

    owner = Person.objects.first()
    holding = holdings.create_holding(
        actor,
        audit,
        holdings.HoldingSpec(
            kind="p2p",
            display_name="Loan book",
            shares=[(owner.id, dec(100), None)],
            effective_from=D(2024, 1, 1),
            custom=holdings.CustomSpec("p2p_loan", "Loan book"),
        ),
    )
    rec(
        actor,
        audit,
        holding,
        "purchase",
        D(2024, 1, 2),
        quantity=dec("1"),
        gross_amount=dec("1000"),
    )
    paid = rec(
        actor,
        audit,
        holding,
        "p2p_repayment",
        D(2024, 2, 1),
        principal_amount=dec("100"),
        interest_amount=dec("10"),
    )
    assert paid.gross_amount == dec("110.0000")
    interest_only = rec(
        actor, audit, holding, "p2p_repayment", D(2024, 3, 1), interest_amount=dec("5")
    )
    assert interest_only.cash_leg_status == "pending_match"
    bad = rec(actor, audit, holding, "p2p_default", D(2024, 4, 1), principal_amount=dec("200"))
    assert bad.cash_leg_status == "not_applicable"


def test_validation_rules(actor, audit, make_holding, buy):
    holding = make_holding()
    buy(holding, D(2024, 1, 1), "10", "100")
    cases: list[tuple[str, dict[str, Any]]] = [
        ("dividend_payout", {"quantity": dec("1"), "gross_amount": dec("5")}),
        ("purchase", {"quantity": dec("0"), "price": dec("1")}),
        ("split", {}),
        (
            "purchase",
            {
                "quantity": dec("1"),
                "price": dec("1"),
                "charges": [txns.ChargeInput("stt", dec("-1"))],
            },
        ),
        ("purchase", {"quantity": dec("1"), "price": dec("1"), "gross_amount": dec("-5")}),
        (
            "purchase",
            {
                "quantity": dec("1"),
                "price": dec("1"),
                "charges": [txns.ChargeInput("tds", dec("1"))],
            },
        ),
        (
            "dividend_payout",
            {"gross_amount": dec("5"), "charges": [txns.ChargeInput("stt", dec("1"))]},
        ),
    ]
    for type_, kw in cases:
        with pytest.raises(errors.InvalidTransaction):
            rec(actor, audit, holding, type_, D(2024, 2, 1), **kw)


def test_charges_change_the_net_amount(actor, audit, make_holding, buy):
    holding = make_holding()
    bought = buy(
        holding, D(2024, 1, 1), "10", "100", charges=[txns.ChargeInput("stamp_duty", dec("5"))]
    )
    assert bought.net_amount == dec("1005.0000")
    sold = rec(
        actor,
        audit,
        holding,
        "sale",
        D(2024, 2, 1),
        quantity=dec("5"),
        price=dec("120"),
        charges=[txns.ChargeInput("brokerage", dec("10"))],
    )
    assert sold.net_amount == dec("590.0000")
    div = rec(
        actor,
        audit,
        holding,
        "dividend_payout",
        D(2024, 3, 1),
        gross_amount=dec("100"),
        charges=[txns.ChargeInput("tds", dec("10"))],
    )
    assert div.net_amount == dec("90.0000")


def test_repeat_natural_key_and_reversal_guards(actor, audit, make_holding):
    holding = make_holding()
    kw: dict[str, Any] = {"quantity": dec("1"), "price": dec("10"), "natural_key": "same"}
    first = rec(actor, audit, holding, "purchase", D(2024, 1, 1), **kw)
    assert rec(actor, audit, holding, "purchase", D(2024, 1, 1), **kw).id == first.id
    with pytest.raises(errors.InvalidTransaction):
        txns.reverse(actor, audit, holding, first, "  ")
    undo = txns.reverse(actor, audit, holding, first, "mistake")
    with pytest.raises(errors.AlreadyReversed):
        txns.reverse(actor, audit, holding, first, "again")
    with pytest.raises(errors.AlreadyReversed):
        txns.reverse(actor, audit, holding, undo, "again")


def test_reversal_refused_when_later_sales_depend_on_it(actor, audit, make_holding, buy, sell):
    holding = make_holding()
    first = buy(holding, D(2024, 1, 1), "10", "100")
    sell(holding, D(2024, 2, 1), "10", "120")
    with pytest.raises(Exception):  # noqa: B017
        txns.reverse(actor, audit, holding, first, "mistake")


def test_sale_above_holding_and_transfer_errors(
    actor, audit, make_holding, make_instrument, sell, buy
):
    holding = make_holding()
    buy(holding, D(2024, 1, 1), "1", "10")
    with pytest.raises(errors.SaleExceedsHolding):
        sell(holding, D(2024, 2, 1), "5", "10")
    other = make_holding(display_name="B", instrument_id=make_instrument().id)
    with pytest.raises(errors.SaleExceedsHolding):
        txns.record_transfer(actor, audit, holding, other, D(2024, 3, 1), dec("9"))
    usd = make_holding(
        display_name="USD",
        instrument_id=make_instrument(
            currency="USD", kind="stock", identifier_type="nse_symbol", identifier="U1"
        ).id,
        kind="stock",
        currency="USD",
    )
    with pytest.raises(errors.InvalidTransaction):
        txns.record_switch(actor, audit, holding, usd, D(2024, 3, 1), dec("1"), dec("10"), dec("1"))
    with pytest.raises(errors.SaleExceedsHolding):
        txns.record_switch(
            actor, audit, holding, other, D(2024, 3, 1), dec("9"), dec("10"), dec("1")
        )
    assert InvestmentTransaction.objects.filter(holding=holding).count() == 1
    key = txns.natural_key_for(
        holding, txns.TxnInput("purchase", D(2024, 1, 1), quantity=dec("1")), "r"
    )
    assert key

"""Charges treatment and dividend posting (T066): purchase charges go into cost, sale charges
reduce proceeds, and a dividend of 1,000 with 100 TDS nets 900."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from pfm.investments.application import transactions as txns

D = dt.date
dec = Decimal
pytestmark = pytest.mark.django_db


def rec(actor, audit, holding, kind, day, **kw):
    charges = kw.pop("charges", ())
    return txns.record(actor, audit, holding, txns.TxnInput(kind, day, charges=charges, **kw))


def test_charges_follow_the_rules(actor, audit, make_holding):
    holding = make_holding()
    bought = rec(
        actor, audit, holding, "purchase", D(2024, 1, 1), quantity=dec("10"), price=dec("100"),
        charges=[txns.ChargeInput("stamp_duty", dec("5")), txns.ChargeInput("brokerage", dec("3"))],
    )  # fmt: skip
    assert bought.net_amount == dec("1008.0000")  # charges capitalised into cost
    sold = rec(
        actor, audit, holding, "sale", D(2024, 2, 1), quantity=dec("5"), price=dec("120"),
        charges=[txns.ChargeInput("brokerage", dec("10"))],
    )  # fmt: skip
    assert sold.net_amount == dec("590.0000")  # reduces proceeds


def test_a_dividend_of_1000_with_100_tds_nets_900(actor, audit, make_holding):
    holding = make_holding()
    div = rec(
        actor, audit, holding, "dividend_payout", D(2024, 3, 1), gross_amount=dec("1000"),
        charges=[txns.ChargeInput("tds", dec("100"))],
    )  # fmt: skip
    assert div.gross_amount == dec("1000.0000") and div.net_amount == dec("900.0000")

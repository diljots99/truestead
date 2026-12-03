# ruff: noqa: F811
"""Quickstart scenarios 9 and 11 (T135): no double counting, and nothing accepts a credential or
an order."""

from __future__ import annotations

import datetime as dt
import re
from decimal import Decimal
from pathlib import Path

import pytest

from pfm.investments.application import cash_legs
from pfm.ledger.application import investments_port as ledger
from tests.integration.investments.conftest import *  # noqa: F403
from tests.integration.investments.test_cash_leg_match import bank, pay  # noqa: F401

D = dt.date
dec = Decimal
pytestmark = pytest.mark.django_db
CONTRACT = Path(__file__).parents[4] / "specs/009-investment-portfolio/contracts/openapi.yaml"


def test_scenario_9_a_matched_leg_nets_transit_to_zero_and_untracked_is_a_gap(
    owner_client,
    actor,
    audit,
    bank,
    make_holding,
    buy,
):
    holding = make_holding()
    paid = buy(holding, D(2024, 6, 3), "10", "100")
    assert ledger.transit_balance().amount == dec("-1000.00")  # purchase waiting for its bank line
    pay(owner_client, bank, "2024-06-03", "1000.00")
    assert cash_legs.auto_link(actor, audit) == 1
    assert ledger.transit_balance().amount == dec("0.00")
    paid.refresh_from_db()
    cash_legs.undo(actor, audit, paid)
    assert ledger.transit_balance().amount == dec("-1000.00")
    other = buy(holding, D(2024, 6, 4), "1", "100")
    funded = cash_legs.fund_untracked(actor, audit, other)
    assert funded.cash_leg_status == "funded_untracked"


def test_scenario_11_no_route_places_an_order_or_takes_a_credential():
    text = CONTRACT.read_text("utf-8")
    paths = re.findall(r"^  (/investments/\S+):", text, re.M)
    assert paths
    assert not [p for p in paths if re.search(r"order|trade|broker|login", p)]
    fields = set(re.findall(r"^\s+(\w+): \{", text, re.M))
    assert not fields & {"password", "pin", "otp", "api_key", "broker_token", "order_type"}

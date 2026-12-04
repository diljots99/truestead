"""F02's investments port (T008): deposit values and bank-line candidates read, never change."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from pfm.accounts.application import investments_port as port
from pfm.common.money import Money

pytestmark = pytest.mark.django_db


def test_no_deposit_accounts_gives_no_valuations(household):
    assert port.deposit_valuations(dt.date(2024, 6, 1)) == []


def test_no_bank_lines_gives_no_candidates_either_way(household):
    for outflow in (True, False):
        assert (
            port.match_candidates(
                amount=Money(Decimal("1000"), "INR"), on=dt.date(2024, 6, 1), outflow=outflow
            )
            == []
        )


def test_zero_is_a_decimal_zero():
    assert port.zero() == Decimal(0)

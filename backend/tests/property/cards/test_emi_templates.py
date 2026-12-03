"""T008: the EMI templates keep every posted state balanced and total owed unchanged."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pfm.common.money import Money
from pfm.ledger.domain.entries import Side
from pfm.ledger.domain.templates import AccountRef, get_template

pytestmark = pytest.mark.property
CARD = AccountRef(uuid.uuid4(), "INR", "liability")
EMI = AccountRef(uuid.uuid4(), "INR", "liability")
amounts = st.integers(1, 10**10).map(lambda n: Money(Decimal(n) / 100, "INR"))


def net(lines, account) -> Decimal:
    """What is owed on an account after the lines (a liability grows with credits)."""
    total = Decimal(0)
    for line in lines:
        if line.account_id == account.id:
            total += line.amount.amount if line.side is Side.CREDIT else -line.amount.amount
    return total


@given(amounts)
def test_conversion_balances_and_leaves_total_owed_unchanged(amount) -> None:
    lines = get_template("emi_conversion")(amount=amount, card=CARD, emi_principal=EMI)
    debits = sum(ln.amount.amount for ln in lines if ln.side is Side.DEBIT)
    credits = sum(ln.amount.amount for ln in lines if ln.side is Side.CREDIT)
    assert debits == credits
    assert net(lines, CARD) + net(lines, EMI) == 0


@given(amounts)
def test_instalment_balances_and_leaves_total_owed_unchanged(amount) -> None:
    lines = get_template("emi_instalment")(principal=amount, card=CARD, emi_principal=EMI)
    assert sum(ln.amount.amount for ln in lines if ln.side is Side.DEBIT) == sum(
        ln.amount.amount for ln in lines if ln.side is Side.CREDIT
    )
    assert net(lines, CARD) + net(lines, EMI) == 0
    assert net(lines, CARD) == amount.amount  # the billed principal now sits on the card


@given(amounts)
def test_conversion_then_instalments_return_to_the_start(amount) -> None:
    conv = get_template("emi_conversion")(amount=amount, card=CARD, emi_principal=EMI)
    back = get_template("emi_instalment")(principal=amount, card=CARD, emi_principal=EMI)
    assert net(conv, CARD) + net(back, CARD) == 0 and net(conv, EMI) + net(back, EMI) == 0


def test_only_liability_accounts_are_allowed() -> None:
    asset = AccountRef(uuid.uuid4(), "INR", "asset")
    for kind, key in (("emi_conversion", "amount"), ("emi_instalment", "principal")):
        with pytest.raises(ValueError):
            get_template(kind)(**{key: Money(Decimal(1), "INR")}, card=asset, emi_principal=EMI)

"""F06 ledger templates: the refusal of a non-asset holding and the less-common directions."""

from __future__ import annotations

import uuid
from decimal import Decimal

import pytest

from pfm.common.money import Money
from pfm.ledger.domain.entries import Side
from pfm.ledger.domain.templates import AccountRef, get_template

INR = "INR"


def ref(kind: str) -> AccountRef:
    return AccountRef(uuid.uuid4(), INR, kind)


def money(value: str) -> Money:
    return Money(Decimal(value), INR)


def test_a_holding_must_be_an_asset_account():
    with pytest.raises(ValueError, match="asset"):
        get_template("investment_purchase")(
            cost=money("100"), holding=ref("expense"), transit=ref("asset")
        )


def test_untracked_funding_runs_both_ways():
    fn = get_template("investment_untracked_funding")
    transit, equity = ref("asset"), ref("equity")
    out = fn(amount=money("50"), transit=transit, equity=equity, outflow=True)
    assert [line.side for line in out] == [Side.DEBIT, Side.CREDIT]
    back = fn(amount=money("50"), transit=transit, equity=equity, outflow=False)
    assert [line.side for line in back] == [Side.DEBIT, Side.CREDIT]
    assert back[0].account_id == equity.id and back[1].account_id == transit.id


def test_a_cost_adjustment_can_move_gain_either_way():
    fn = get_template("investment_cost_adjustment")
    holding, gain = ref("asset"), ref("income")
    more = fn(amount=money("5"), holding=holding, gain_account=gain, cost_increased=True)
    assert more[0].account_id == gain.id and more[1].account_id == holding.id
    less = fn(amount=money("5"), holding=holding, gain_account=gain, cost_increased=False)
    assert less[0].account_id == holding.id and less[1].account_id == gain.id

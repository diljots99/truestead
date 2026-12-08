"""F22: the advance-rent release and deposit-settlement templates balance and refuse misuse."""

from __future__ import annotations

import uuid
from decimal import Decimal as D

import pytest

from pfm.common.money import Money
from pfm.ledger.domain.templates import AccountRef, get_template


def ref(kind: str) -> AccountRef:
    return AccountRef(uuid.uuid4(), "INR", kind)


def totals(lines: tuple) -> tuple[D, D]:  # type: ignore[type-arg]
    debit = sum((x.amount.amount for x in lines if x.side.value == "D"), D(0))
    credit = sum((x.amount.amount for x in lines if x.side.value == "C"), D(0))
    return debit, credit


def test_advance_release_balances_and_checks_types() -> None:
    lines = get_template("advance_rent_release")(
        amount=Money(D("5000"), "INR"),
        advance_account=ref("liability"),
        income_account=ref("income"),
    )
    assert totals(lines) == (D("5000"), D("5000"))
    with pytest.raises(ValueError):
        get_template("advance_rent_release")(
            amount=Money(D("1"), "INR"), advance_account=ref("asset"), income_account=ref("income")
        )
    with pytest.raises(ValueError):
        get_template("advance_rent_release")(
            amount=Money(D("1"), "INR"),
            advance_account=ref("liability"),
            income_account=ref("asset"),
        )


def settle(**kw: object) -> tuple:  # type: ignore[type-arg]
    base: dict[str, object] = {
        "held": ref("liability"), "receivable": ref("asset"), "income_account": ref("income"),
        "expense_account": ref("expense"), "currency": "INR", "cost": D(0), "arrears": D(0),
        "recharge": D(0), "refund": D(0), "shortfall": D(0), "refund_from": None,
    }  # fmt: skip
    base.update(kw)
    return get_template("deposit_settlement")(**base)


@pytest.mark.parametrize(
    "kw",
    [
        {"cost": D(8000), "arrears": D(25000), "refund": D(17000), "refund_from": ref("asset")},
        {"cost": D(5000), "refund": D(5000)},  # refund left in the deposit account
        {"cost": D(10000), "shortfall": D(2000)},
        {"recharge": D(700), "arrears": D(300)},
    ],
)
def test_settlement_always_balances(kw: dict[str, object]) -> None:
    debit, credit = totals(settle(**kw))
    assert debit == credit and debit > 0


def test_settlement_refuses_bad_input() -> None:
    with pytest.raises(ValueError):
        settle(held=ref("asset"), cost=D(1))
    with pytest.raises(ValueError):
        settle(income_account=ref("asset"), cost=D(1))
    with pytest.raises(ValueError):
        settle(cost=D(-1))
    with pytest.raises(ValueError):
        settle(refund=D(1), refund_from=ref("income"))
    with pytest.raises(ValueError):
        settle()

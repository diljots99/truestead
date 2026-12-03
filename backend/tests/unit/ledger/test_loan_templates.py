"""T006: the loan posting templates balance and refuse the wrong kinds of account."""

from __future__ import annotations

import uuid
from decimal import Decimal as D

import pytest
from hypothesis import given
from hypothesis import strategies as st

from pfm.common.money import Money
from pfm.ledger.domain.entries import Side
from pfm.ledger.domain.templates import AccountRef, ChargePart, get_template


def acct(kind: str) -> AccountRef:
    return AccountRef(uuid.uuid4(), "INR", kind)


def m(value: str) -> Money:
    return Money(D(value), "INR")


def balanced(lines: tuple) -> bool:  # type: ignore[type-arg]
    debit = sum((line.amount.amount for line in lines if line.side is Side.DEBIT), start=D(0))
    credit = sum((line.amount.amount for line in lines if line.side is Side.CREDIT), start=D(0))
    return debit == credit


@given(
    principal=st.integers(0, 10**7),
    interest=st.integers(0, 10**6),
    fee=st.integers(0, 10**5),
    untracked=st.booleans(),
)
def test_loan_payment_balances_and_principal_is_not_an_expense(
    principal: int, interest: int, fee: int, untracked: bool
) -> None:
    loan, bank, expense, payables = (
        acct("liability"),
        acct("asset"),
        acct("expense"),
        acct("liability"),
    )
    if principal + interest + fee == 0:
        return
    lines = get_template("loan_payment")(
        principal=m(str(principal)),
        interest=m(str(interest)),
        from_account=bank,
        loan=loan,
        interest_account=expense,
        charges=(ChargePart(m(str(fee)), expense),),
        untracked_payer=payables if untracked else None,
    )
    assert balanced(lines)
    expense_debits = sum((x.amount.amount for x in lines if x.account_id == expense.id), start=D(0))
    assert expense_debits == D(interest + fee)


def test_loan_payment_guards() -> None:
    f = get_template("loan_payment")
    bad = {
        "principal": m("1"),
        "interest": None,
        "from_account": acct("asset"),
        "loan": acct("liability"),
        "interest_account": acct("expense"),
    }
    with pytest.raises(ValueError, match="payable"):
        f(**{**bad, "untracked_payer": acct("asset")})
    with pytest.raises(ValueError, match="expense"):
        f(**{**bad, "charges": (ChargePart(m("1"), acct("asset")),)})
    with pytest.raises(ValueError, match="needs an amount"):
        f(**{**bad, "principal": m("0")})
    assert len(f(**{**bad, "charges": (ChargePart(m("0"), acct("expense")),)})) == 2


def test_disbursal_and_refinance_templates() -> None:
    to_acct, to_party = (
        get_template("loan_disbursal_to_account"),
        get_template("loan_disbursal_to_party"),
    )
    assert balanced(to_acct(amount=m("5"), bank=acct("asset"), loan=acct("liability")))
    assert balanced(to_party(amount=m("5"), pending=acct("asset"), loan=acct("liability")))
    with pytest.raises(ValueError, match="asset account"):
        to_acct(amount=m("5"), bank=acct("liability"), loan=acct("liability"))
    with pytest.raises(ValueError, match="pending"):
        to_party(amount=m("5"), pending=acct("liability"), loan=acct("liability"))
    refi = get_template("loan_disbursal_refinance")
    common = {"old_loan": acct("liability"), "new_loan": acct("liability"), "bank": acct("asset")}
    lines = refi(
        cleared=m("120"), topup=m("80"), fees=m("1"), fee_account=acct("expense"), **common
    )
    assert balanced(lines)
    assert balanced(refi(cleared=m("120"), topup=None, fees=None, **{**common, "bank": None}))
    with pytest.raises(ValueError, match="two loan"):
        refi(cleared=m("1"), topup=None, fees=None, **{**common, "old_loan": acct("asset")})
    with pytest.raises(ValueError, match="asset account"):
        refi(cleared=m("1"), topup=m("1"), fees=None, **{**common, "bank": None})
    with pytest.raises(ValueError, match="expense"):
        refi(cleared=m("1"), topup=None, fees=m("1"), fee_account=None, **common)


def test_receivable_and_capitalised_templates() -> None:
    adv, rep, cap = (
        get_template(k)
        for k in (
            "loan_receivable_advance",
            "loan_receivable_repayment",
            "loan_capitalised_interest",
        )
    )
    assert balanced(adv(amount=m("9"), receivable=acct("asset"), bank=acct("asset")))
    with pytest.raises(ValueError, match="two asset"):
        adv(amount=m("9"), receivable=acct("liability"), bank=acct("asset"))
    income = acct("income")
    assert balanced(
        rep(
            principal=m("9"),
            interest=m("1"),
            bank=acct("asset"),
            receivable=acct("asset"),
            income_account=income,
        )
    )
    assert balanced(
        rep(
            principal=m("0"),
            interest=m("1"),
            bank=acct("asset"),
            receivable=acct("asset"),
            income_account=income,
        )
    )
    assert balanced(
        rep(principal=m("9"), interest=None, bank=acct("asset"), receivable=acct("asset"))
    )
    with pytest.raises(ValueError, match="two asset"):
        rep(principal=m("9"), interest=None, bank=acct("liability"), receivable=acct("asset"))
    with pytest.raises(ValueError, match="income"):
        rep(principal=m("9"), interest=m("1"), bank=acct("asset"), receivable=acct("asset"))
    with pytest.raises(ValueError, match="needs an amount"):
        rep(principal=m("0"), interest=None, bank=acct("asset"), receivable=acct("asset"))
    assert balanced(cap(amount=m("3"), interest_account=acct("expense"), loan=acct("liability")))
    with pytest.raises(ValueError, match="Capitalised"):
        cap(amount=m("3"), interest_account=acct("income"), loan=acct("liability"))

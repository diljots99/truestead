"""Income/expense templates (T044), queries, visibility, bootstrap steps and MoneyField."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

import pytest
from rest_framework import serializers

from pfm.common.money import Money
from pfm.ledger.domain.entries import Side
from pfm.ledger.domain.templates import AccountRef, get_template

EXP = AccountRef(uuid.uuid4(), "INR", "expense")
INC = AccountRef(uuid.uuid4(), "INR", "income")
BANK = AccountRef(uuid.uuid4(), "INR", "asset")
CARD = AccountRef(uuid.uuid4(), "INR", "liability")


def test_expense_template_debits_expense_credits_payer() -> None:
    cat = uuid.uuid4()
    lines = get_template("expense")(
        amount=Money("450"), expense_account=EXP, paid_from=CARD, category_id=cat, memo="veg"
    )
    assert [(ln.account_id, ln.side) for ln in lines] == [
        (EXP.id, Side.DEBIT),
        (CARD.id, Side.CREDIT),
    ]
    assert lines[0].category_id == cat and lines[0].memo == "veg"


def test_income_template_debits_bank_credits_income() -> None:
    lines = get_template("income")(amount=Money("100"), income_account=INC, received_into=BANK)
    assert [(ln.account_id, ln.side) for ln in lines] == [
        (BANK.id, Side.DEBIT),
        (INC.id, Side.CREDIT),
    ]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"expense_account": BANK, "paid_from": BANK},
        {"expense_account": EXP, "paid_from": INC},
    ],
)
def test_expense_template_checks_account_types(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        get_template("expense")(amount=Money("1"), **kwargs)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"income_account": BANK, "received_into": BANK},
        {"income_account": INC, "received_into": EXP},
    ],
)
def test_income_template_checks_account_types(kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        get_template("income")(amount=Money("1"), **kwargs)


def test_money_field_round_trip_and_errors() -> None:
    from pfm.ledger.api.common import MoneyField, money

    field = MoneyField()
    assert field.to_internal_value({"amount": "450.00", "currency": "INR"}) == Money("450.00")
    assert field.to_internal_value({"amount": "1"}) == Money("1", "INR")
    for bad in ({"amount": 450.0}, "450", {"amount": "abc"}, {"amount": "1", "currency": "inr"}):
        with pytest.raises(serializers.ValidationError):
            field.to_internal_value(bad)
    assert money("450", "INR") == {"amount": "450.00", "currency": "INR"}


@pytest.mark.django_db
def test_queries_without_a_date_and_repository_helpers(accounts: dict[str, Any]) -> None:
    from pfm.ledger.application import queries
    from pfm.ledger.infrastructure import repositories

    assert queries.account_balance(accounts["hdfc"]).amount == 0
    assert list(queries.entries_for_account(accounts["hdfc"].id)) == []
    assert repositories.get_account(accounts["hdfc"].id) == accounts["hdfc"]
    assert repositories.system_account("SYS-FX").name == "Currency exchange"
    assert set(repositories.accounts_by_id([accounts["hdfc"].id])) == {accounts["hdfc"].id}
    assert queries.nature(accounts["hdfc"], Money("-5")) == "owed"
    assert queries.nature(accounts["icici"], Money("-5")) == "owned"


@pytest.mark.django_db
def test_visibility_helpers(household: Any, accounts: dict[str, Any]) -> None:
    from pfm.identity.application.membership import Actor
    from pfm.ledger.application.visibility import can_see_entry

    owner = Actor(1, "owner", uuid.uuid4())
    member = Actor(2, "member", uuid.uuid4())
    assert can_see_entry(owner, {accounts["hdfc"].id})
    assert not can_see_entry(member, {accounts["hdfc"].id})


@pytest.mark.django_db
def test_bootstrap_runs_registered_steps_and_is_idempotent(household: Any) -> None:
    from pfm.ledger.application import bootstrap

    seen: list[uuid.UUID] = []
    bootstrap.register_bootstrap_step(seen.append)
    try:
        bootstrap.bootstrap_household(household["tenant"].id)
    finally:
        bootstrap._extra_steps.remove(seen.append)
    assert seen == [household["tenant"].id]


def test_idempotent_does_not_store_server_errors(monkeypatch: Any) -> None:
    from rest_framework.response import Response

    from pfm.common import idempotency

    class FakeQS:
        def first(self) -> None:
            return None

        def delete(self) -> None:
            return None

    stored: list[Any] = []
    monkeypatch.setattr(idempotency.IdempotencyKey.objects, "filter", lambda **k: FakeQS())
    monkeypatch.setattr(idempotency.IdempotencyKey.objects, "create", lambda **k: stored.append(k))
    monkeypatch.setattr(
        idempotency,
        "get_clock",
        lambda: type("C", (), {"now": lambda s: dt.datetime.now(dt.UTC)})(),
    )
    request = type(
        "R",
        (),
        {"headers": {"Idempotency-Key": "k" * 16}, "data": {}, "method": "POST", "path": "/x"},
    )()
    view = idempotency.idempotent(lambda self, req: Response({"err": 1}, status=500))
    assert view(None, request).status_code == 500
    assert stored == []


def test_fee_template_debits_the_expense_and_credits_where_it_was_charged() -> None:
    cat = uuid.uuid4()
    lines = get_template("fee")(
        amount=Money("10"), expense_account=EXP, charged_to=CARD, category_id=cat, memo="m"
    )
    assert [(ln.account_id, ln.side) for ln in lines] == [
        (EXP.id, Side.DEBIT),
        (CARD.id, Side.CREDIT),
    ]
    assert lines[0].category_id == cat
    for bad in (
        {"expense_account": INC, "charged_to": CARD, "amount": Money("10")},
        {"expense_account": EXP, "charged_to": INC, "amount": Money("10")},
        {"expense_account": EXP, "charged_to": CARD, "amount": Money("0")},
        {"expense_account": EXP, "charged_to": CARD, "amount": Money("-1")},
    ):
        with pytest.raises(ValueError):
            get_template("fee")(**bad)


def test_interest_credit_template_splits_net_tax_and_gross() -> None:
    tds = AccountRef(uuid.uuid4(), "INR", "asset")
    lines = get_template("interest_credit")(
        gross=Money("1750"), tds=Money("175"), receiving=BANK, tds_account=tds, income_account=INC
    )
    assert [(ln.account_id, ln.side, ln.amount) for ln in lines] == [
        (BANK.id, Side.DEBIT, Money("1575")),
        (tds.id, Side.DEBIT, Money("175")),
        (INC.id, Side.CREDIT, Money("1750")),
    ]
    no_tax = get_template("interest_credit")(
        gross=Money("100"), tds=Money("0"), receiving=BANK, tds_account=tds, income_account=INC
    )
    assert len(no_tax) == 2
    all_tax = get_template("interest_credit")(
        gross=Money("100"), tds=Money("100"), receiving=BANK, tds_account=tds, income_account=INC
    )
    assert [ln.side for ln in all_tax] == [Side.DEBIT, Side.CREDIT]
    for bad in (
        {"income_account": EXP},
        {"receiving": INC},
        {"tds_account": INC},
        {"gross": Money("0")},
        {"tds": Money("-1")},
        {"tds": Money("200")},
    ):
        args: dict = {
            "gross": Money("100"),
            "tds": Money("0"),
            "receiving": BANK,
            "tds_account": tds,
            "income_account": INC,
        } | bad
        with pytest.raises(ValueError):
            get_template("interest_credit")(**args)

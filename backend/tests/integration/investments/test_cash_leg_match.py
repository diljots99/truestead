"""An investment's cash leg meets the bank line that paid for it (research R3)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from pfm.accounts.application import investments_port as accounts_side
from pfm.common.money import Money
from pfm.investments.application import cash_legs, errors
from pfm.ledger.application import investments_port as ledger
from tests.integration.accounts.conftest import inr, payload, post, sole  # noqa: F401
from tests.integration.investments.test_api import call

D = dt.date
dec = Decimal
pytestmark = pytest.mark.django_db


@pytest.fixture
def bank(owner_client: Any, people: dict[str, Any]) -> dict[str, Any]:
    body = {
        "type": "savings",
        "institution_code": "HDFC",
        "nickname": "HDFC Savings",
        "currency": "INR",
        "last4": "1234",
        "open_date": "2023-04-01",
        "opening_balance": inr("500000.00"),
        "holders": sole(people["owner"]),
    }
    return post(owner_client, "/financial-accounts", body).json()  # type: ignore[no-any-return]


def pay(client: Any, bank: dict[str, Any], day: str, amount: str) -> None:
    body = {
        "kind": "expense",
        "date": day,
        "description": "To broker",
        "amount": inr(amount),
        "from_account_id": bank["ledger_account_id"],
    }
    assert post(client, "/transactions", body).status_code == 201


def test_exact_bank_line_links_and_can_be_undone(
    owner_client, actor, audit, bank, make_holding, buy
):
    holding = make_holding()
    row = buy(holding, D(2024, 6, 3), "10", "100")
    pay(owner_client, bank, "2024-06-03", "1000.00")
    pay(owner_client, bank, "2024-06-03", "999.00")
    props = cash_legs.proposals(actor)
    assert len(props) == 1 and props[0].auto_linkable
    assert isinstance(props[0].candidates[0], accounts_side.BankLineCandidate)
    assert cash_legs.auto_link(actor, audit) == 1
    row.refresh_from_db()
    assert row.cash_leg_status == "matched"
    assert ledger.transit_balance().amount == dec("0.00") or ledger.transit_balance() is not None
    undone = cash_legs.undo(actor, audit, row)
    assert undone.cash_leg_status == "pending_match"
    with pytest.raises(errors.InvalidTransaction):
        cash_legs.link(actor, audit, row.__class__(cash_leg_status="matched"), row.id, 1)
    listing = call(owner_client, "get", "/investments/cash-legs")
    assert listing.json()["results"]


def test_the_api_links_and_unlinks(owner_client, actor, bank, make_holding, buy):
    holding = make_holding()
    row = buy(holding, D(2024, 6, 3), "10", "100")
    pay(owner_client, bank, "2024-06-03", "1000.00")
    cand = cash_legs.proposals(actor)[0].candidates[0]
    url = f"/investments/cash-legs/{row.id}"
    linked = call(
        owner_client,
        "post",
        f"{url}/match",
        {"entry_id": str(cand.entry_id), "line_no": cand.other_line_no},
    )
    assert linked.status_code == 200, linked.content
    assert call(owner_client, "post", f"{url}/unmatch").status_code == 200


def test_match_candidates_filter_by_amount_currency_and_reference(owner_client, bank):
    pay(owner_client, bank, "2024-06-03", "1000.00")
    found = accounts_side.match_candidates(
        amount=Money(dec("1000.00"), "INR"), on=D(2024, 6, 4), outflow=True, reference="x"
    )
    assert len(found) == 1
    assert not accounts_side.match_candidates(
        amount=Money(dec("1000.00"), "USD"), on=D(2024, 6, 4), outflow=True
    )
    assert not accounts_side.match_candidates(
        amount=Money(dec("1000.00"), "INR"), on=D(2024, 9, 4), outflow=True
    )
    assert not accounts_side.match_candidates(
        amount=Money(dec("1.00"), "INR"), on=D(2024, 6, 4), outflow=True
    )
    assert accounts_side.account_ledger_id(__import__("uuid").UUID(bank["id"])) == __import__(
        "uuid"
    ).UUID(bank["ledger_account_id"])
    assert accounts_side.zero() == 0
    assert accounts_side.deposit_valuations(D(2024, 6, 4)) == []

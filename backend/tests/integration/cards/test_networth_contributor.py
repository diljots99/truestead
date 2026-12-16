"""Cards as a net-worth contributor: billed and unbilled owed, credit balances, Unknown opening."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.accounts.infrastructure.models import FinancialAccount
from pfm.cards.application import owed
from pfm.cards.application.networth_adapter import CardsContributor
from pfm.cards.infrastructure.models import CardProfile
from pfm.common.networth_contract import FactStatus, Kind, Side, UnknownReason
from pfm.identity.application.membership import actor_for
from tests.integration.cards.conftest import D, make_card, tx

pytestmark = pytest.mark.django_db
DAY = D(2026, 11, 30)


def items(day: Any = DAY, who: Any = None) -> list[Any]:
    return CardsContributor().positions([day], None, who)[day]


def opened_card(client: APIClient, folks: dict[str, Any]) -> dict[str, Any]:
    """A card whose opening balance (nothing owed) is known."""
    card = make_card(client, folks)
    FinancialAccount.objects.filter(id=card["id"]).update(opening_balance_known=True)
    return card


def test_spending_is_owed_once_and_split_across_holders(
    owner_client: APIClient, folks: dict[str, Any], bank: dict[str, Any]
) -> None:
    card = opened_card(owner_client, folks)
    tx(owner_client, "expense", "2026-11-10", "1500.00", from_account_id=card["ledger_account_id"])
    (item,) = items()
    assert (item.side, item.kind, item.value_inr) == (
        Side.LIABILITY,
        Kind.CARD_UNBILLED,
        Decimal("1500.00"),
    )
    assert sum(s.responsibility_inr for s in item.shares) == item.value_inr
    assert items(D(2026, 11, 9)) == []  # nothing was owed yet


def test_a_card_in_credit_is_money_owed_to_the_household(
    owner_client: APIClient, folks: dict[str, Any], bank: dict[str, Any]
) -> None:
    card = opened_card(owner_client, folks)
    paid = {"from_account_id": bank["ledger_account_id"]}
    paid["to_account_id"] = card["ledger_account_id"]
    tx(owner_client, "card_payment", "2026-11-12", "200.00", **paid)
    (item,) = items()
    assert (item.side, item.kind, item.value_inr) == (
        Side.ASSET,
        Kind.CARD_CREDIT_BALANCE,
        Decimal("200.00"),
    )


def test_unknown_opening_balance_is_unknown_never_zero(
    owner_client: APIClient, folks: dict[str, Any]
) -> None:
    make_card(owner_client, folks)
    (item,) = items()
    assert item.value_inr is None
    assert item.unknown_reason is UnknownReason.UNKNOWN_OPENING_BALANCE


def test_owner_reads_all_and_a_stranger_reads_none(
    owner_client: APIClient, household: Any, folks: dict[str, Any]
) -> None:
    card = opened_card(owner_client, folks)
    tx(owner_client, "expense", "2026-11-10", "100.00", from_account_id=card["ledger_account_id"])
    assert len(items(who=None)) == 1
    assert actor_for(household["owner"].pk).person_id == folks["owner"]
    assert items(who=folks["spouse"]) == []
    assert Kind.CARD_EMI_PRINCIPAL in CardsContributor().coverage().kinds


def test_billed_and_emi_principal_come_from_the_card_reading(
    owner_client: APIClient, folks: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    opened_card(owner_client, folks)
    reading = owed.Owed(Decimal("300"), Decimal("0"), Decimal("900"), Decimal("1200"), True)
    monkeypatch.setattr(owed, "owed_series", lambda p, c, days: {d: reading for d in days})
    found = {i.kind: i for i in items()}
    assert set(found) == {Kind.CARD_BILLED, Kind.CARD_EMI_PRINCIPAL}
    assert found[Kind.CARD_EMI_PRINCIPAL].fact_status is FactStatus.INFERRED


def test_no_profile_falls_back_to_the_ledger_and_foreign_is_unknown(
    owner_client: APIClient, folks: dict[str, Any], bank: dict[str, Any]
) -> None:
    card = opened_card(owner_client, folks)
    tx(owner_client, "expense", "2026-11-10", "70.00", from_account_id=card["ledger_account_id"])
    CardProfile.objects.filter(account_id=card["id"]).update(account_id=bank["id"])
    (item,) = items()
    assert (item.kind, item.value_inr) == (Kind.CARD_UNBILLED, Decimal("70.00"))
    assert items(D(2000, 1, 1)) == []  # before the card was opened
    FinancialAccount.objects.filter(id=card["id"]).update(currency="USD")
    (item,) = items()
    assert item.unknown_reason is UnknownReason.NO_EXCHANGE_RATE

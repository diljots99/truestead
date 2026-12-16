"""Tenant deposits held are a liability of what is still held on the date (F19 FR-009)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from pfm.common.networth_contract import Kind, Side
from pfm.properties.application import deposits
from pfm.properties.application.networth_adapter import PropertiesContributor
from pfm.properties.infrastructure import models as m
from tests.integration.properties.conftest import TODAY

pytestmark = pytest.mark.django_db


def items(day: dt.date = TODAY, who: Any = None) -> list[Any]:
    return PropertiesContributor().positions([day], None, who)[day]


def test_a_deposit_is_owed_back_until_it_is_released(
    actor: Any, tenancy: m.Tenancy, fakes: Any
) -> None:
    assert items() == []  # agreed is not held
    deposits.receive_deposit(actor, tenancy, Decimal("75000"), dt.date(2026, 11, 1))
    (item,) = items()
    assert (item.side, item.kind, item.value_inr) == (
        Side.LIABILITY,
        Kind.OTHER_PAYABLE,
        Decimal("75000.00"),
    )
    assert sum(s.responsibility_inr for s in item.shares) == item.value_inr
    assert items(dt.date(2026, 10, 31)) == []
    deposits.start_move_out(
        actor, tenancy, dt.date(2026, 11, 30), "ok", [{"kind": "cost", "amount": "11500"}]
    )
    deposits.settle(actor, tenancy, TODAY)
    assert items() == []


def test_only_holders_see_it(actor: Any, tenancy: m.Tenancy, fakes: Any) -> None:
    deposits.receive_deposit(actor, tenancy, Decimal("1000"), dt.date(2026, 11, 1))
    assert len(items(who=tenancy.collecting_person_id)) == 1  # holds half of the flat
    assert items(who=tenancy.id) == []
    assert PropertiesContributor().coverage().kinds == {Kind.OTHER_PAYABLE}


def test_a_shortfall_still_owed_by_the_tenant_is_not_part_of_the_deposit(
    actor: Any, tenancy: m.Tenancy, fakes: Any
) -> None:
    deposits.receive_deposit(actor, tenancy, Decimal("1000"), dt.date(2026, 11, 1))
    m.DepositEvent.objects.create(
        tenancy=tenancy,
        kind="shortfall_receivable",
        amount=Decimal("250"),
        occurred_on=dt.date(2026, 11, 2),
    )
    (item,) = items()
    assert item.value_inr == Decimal("1000.00")

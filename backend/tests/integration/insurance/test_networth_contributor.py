"""Savings policies as a net-worth contributor: the stated value, else Unknown."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.common.networth_contract import Kind, UnknownReason
from pfm.insurance.application.networth_adapter import InsuranceContributor
from pfm.insurance.infrastructure.models import (
    PolicyAccessGrant,
    PolicyAccessGrantArea,
    PolicyValue,
)
from pfm.ledger.infrastructure.models import LedgerAccount

pytestmark = pytest.mark.django_db
DAY = dt.date(2026, 11, 30)


def items(day: dt.date = DAY) -> list[Any]:
    return InsuranceContributor().positions([day], None, None)[day]


def test_protection_policies_are_not_assets(make_policy: Any) -> None:
    make_policy()
    assert items() == []


def test_savings_policy_is_unknown_until_a_value_is_stated(make_policy: Any) -> None:
    account = LedgerAccount.objects.create(code="POL-X", name="Policy asset", type="asset")
    policy = make_policy(policy_type="endowment", treatment="savings", ledger_account_id=account.id)
    (item,) = items()
    assert item.value_inr is None
    assert item.unknown_reason is UnknownReason.NO_VALUATION
    PolicyValue.objects.create(
        policy=policy,
        value_kind="surrender",
        amount=Decimal("125000.00"),
        as_of_date=dt.date(2026, 10, 1),
        source="owner_entry",
    )
    (item,) = items()
    assert (item.kind, item.value_inr) == (Kind.OTHER_ASSET, Decimal("125000.00"))
    assert sum(s.legal_inr for s in item.shares) == item.value_inr
    assert items(dt.date(2024, 12, 31)) == []  # the policy had not started
    assert InsuranceContributor().coverage().kinds == {Kind.OTHER_ASSET}


def test_a_grant_without_details_does_not_reveal_the_value(
    make_policy: Any, owner_person: Any
) -> None:
    account = LedgerAccount.objects.create(code="POL-Y", name="Policy asset", type="asset")
    policy = make_policy(policy_type="endowment", treatment="savings", ledger_account_id=account.id)
    member = uuid.uuid4()
    grant = PolicyAccessGrant.objects.create(grantee_person_id=member, granted_by=owner_person.id)
    area = PolicyAccessGrantArea.objects.create(
        grant=grant, policy=policy, area="documents", access="read"
    )

    def seen() -> list[Any]:
        return InsuranceContributor().positions([DAY], None, member)[DAY]

    assert seen() == []
    PolicyAccessGrantArea.objects.filter(id=area.id).update(area="details")
    assert len(seen()) == 1

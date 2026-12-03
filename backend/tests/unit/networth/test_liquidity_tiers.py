"""T042: kind-to-tier table."""

from __future__ import annotations

import datetime as dt

import pytest

from pfm.common.networth_contract import Kind
from pfm.networth.domain.liquidity import Tier, tier_of
from tests.fakes.networth import item

D = dt.date
TODAY = D(2026, 11, 30)


@pytest.mark.parametrize(
    ("kind", "extra", "tier"),
    [
        (Kind.BANK_ACCOUNT, {}, Tier.IMMEDIATE),
        (Kind.CASH, {}, Tier.IMMEDIATE),
        (Kind.WALLET, {}, Tier.IMMEDIATE),
        (Kind.FIXED_DEPOSIT, {}, Tier.NOTICE),
        (Kind.RECURRING_DEPOSIT, {}, Tier.NOTICE),
        (Kind.LIQUID_FUND, {}, Tier.NOTICE),
        (Kind.MUTUAL_FUND, {}, Tier.NONE),
        (Kind.STOCK, {}, Tier.NONE),
        (Kind.EPF, {}, Tier.LOCKED),
        (Kind.PPF, {}, Tier.LOCKED),
        (Kind.NPS, {}, Tier.LOCKED),
        (Kind.SGB, {"maturity_date": D(2030, 1, 1)}, Tier.LOCKED),
        (Kind.SGB, {"maturity_date": D(2026, 11, 30)}, Tier.NONE),
        (Kind.SGB, {}, Tier.LOCKED),
        (Kind.GOLD_PHYSICAL, {"pledged": True}, Tier.LOCKED),
        (Kind.GOLD_PHYSICAL, {}, Tier.NONE),
        (Kind.GOLD_DIGITAL, {"pledged": True}, Tier.LOCKED),
        (Kind.RECEIVABLE_PERSON, {}, Tier.NONE),
        (Kind.HOME_LOAN, {}, Tier.NONE),
    ],
)
def test_tier(kind: Kind, extra: dict, tier: Tier) -> None:  # type: ignore[type-arg]
    assert tier_of(item(kind, **extra), TODAY) is tier

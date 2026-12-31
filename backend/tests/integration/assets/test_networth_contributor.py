"""The asset register as a net-worth contributor: property, vehicles and appliances."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from pfm.assets.application.networth_adapter import AssetsContributor
from pfm.assets.infrastructure.models import AssetDisposal
from pfm.common.networth_contract import Kind, Side

pytestmark = pytest.mark.django_db
DAY = dt.date(2026, 11, 30)


def items(day: dt.date = DAY) -> list[Any]:
    return AssetsContributor().positions([day], None, None)[day]


def test_an_appliance_is_counted_once_at_its_estimate(make_asset: Any) -> None:
    make_asset("60000.00")
    (item,) = items()
    assert (item.side, item.kind, item.value_inr) == (
        Side.ASSET,
        Kind.OTHER_ASSET,
        Decimal("60000.00"),
    )
    assert item.estimated
    assert sum(s.legal_inr for s in item.shares) == item.value_inr
    assert items(dt.date(2026, 11, 9)) == []  # not bought yet


def test_the_latest_valuation_wins_and_category_sets_the_line(make_asset: Any, api: Any) -> None:
    asset = make_asset("60000.00", category="vehicle", name="Scooter")
    response = api.post(
        f"/assets/{asset['id']}/valuations",
        {
            "value": {"amount": "45000.00", "currency": "INR"},
            "method": "owner_valuation",
            "source": "resale listing",
            "value_date": "2026-11-20",
        },
    )
    assert response.status_code == 201, response.content
    (item,) = items()
    assert (item.kind, item.value_inr) == (Kind.VEHICLE, Decimal("45000.00"))
    assert Kind.PROPERTY in AssetsContributor().coverage().kinds


def test_a_disposed_asset_counts_only_before_the_disposal(make_asset: Any, api: Any) -> None:
    asset = make_asset("60000.00")
    response = api.post(f"/assets/{asset['id']}/disposal", {"type": "written_off"})
    assert response.status_code in (200, 201), response.content
    assert items() == []
    assert len(items(dt.date(2026, 11, 29))) == 1
    AssetDisposal.objects.all().update(state="reversed")
    assert items(dt.date(2026, 11, 29)) == []  # closed with no record of when

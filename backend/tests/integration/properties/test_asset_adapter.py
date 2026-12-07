"""The real asset adapter reads a property's name and legal holders from the register (F15)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.assets.infrastructure.models import Asset, AssetHoldingShare, AssetHoldingVersion
from pfm.properties.application import ports
from pfm.properties.infrastructure.adapters.assets import AssetAdapter

pytestmark = pytest.mark.django_db


def _asset(household: Any, category: str = "property", state: str = "active") -> Asset:
    tenant = household["tenant"].id
    asset = Asset.objects.create(tenant_id=tenant, category=category, name="Flat 4B", state=state)
    version = AssetHoldingVersion.objects.create(
        tenant_id=tenant, asset=asset, effective_from=dt.date(2026, 1, 1)
    )
    for n, legal in ((1, "60"), (2, "40"), (3, "0")):
        AssetHoldingShare.objects.create(
            tenant_id=tenant,
            version=version,
            person_id=uuid.UUID(int=n),
            legal_pct=Decimal(legal),
            responsibility_pct=Decimal("33.3333") if n < 3 else Decimal("33.3334"),
        )
    return asset


def test_reads_name_and_legal_holders(household: Any) -> None:
    asset = _asset(household)
    info = AssetAdapter().get_property_asset(asset.id)
    assert info is not None
    assert info.name == "Flat 4B"
    assert [(h.person_id.int, h.percent) for h in info.legal_holders] == [
        (1, Decimal("60")),
        (2, Decimal("40")),
    ]


def test_other_categories_and_closed_assets_are_not_properties(household: Any) -> None:
    assert AssetAdapter().get_property_asset(_asset(household, "vehicle").id) is None
    assert AssetAdapter().get_property_asset(_asset(household, state="closed").id) is None
    assert AssetAdapter().get_property_asset(uuid.uuid4()) is None


def test_the_adapter_is_wired_at_startup() -> None:
    assert isinstance(ports.asset(), AssetAdapter)

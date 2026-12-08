"""The asset register as the source of a property's name and legal holders (F15)."""

from __future__ import annotations

import uuid
from decimal import Decimal

from pfm.assets.application import core
from pfm.assets.infrastructure.models import Asset
from pfm.properties.application import ports as p


class AssetAdapter:
    def get_property_asset(self, asset_id: uuid.UUID) -> p.AssetInfo | None:
        asset = (
            Asset.objects.filter(id=asset_id, category="property").exclude(state="closed").first()
        )
        if asset is None:
            return None
        holders = tuple(
            p.LegalHolder(s.person_id, Decimal(s.legal_pct))
            for s in core.shares_of(asset)
            if s.legal_pct > 0
        )
        return p.AssetInfo(asset.id, asset.name, holders)

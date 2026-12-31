"""The asset register as a net-worth contributor (F07 research R2; F15 plan item 7).

Capitalised assets at the current value rule of the register: the latest stated valuation, else a
depreciation estimate, else Unknown (never cost, never zero). Items tracked for warranty only are
not assets. A disposed asset is still counted for dates before it was disposed of.
"""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence

from pfm.assets.application import core, valuations
from pfm.assets.infrastructure.models import Asset, AssetDisposal, AssetValuation
from pfm.common.networth_contract import (
    ChangeRef,
    CoverageDeclaration,
    FactStatus,
    Kind,
    UnknownReason,
    ValuedItem,
)
from pfm.common.networth_items import valued_item
from pfm.identity.application.membership import reader_for

KIND_OF_CATEGORY = {"vehicle": Kind.VEHICLE, "property": Kind.PROPERTY}


class AssetsContributor:
    module = "assets"

    def positions(
        self,
        as_of_dates: Sequence[dt.date],
        scope_people: Sequence[uuid.UUID] | None,
        acting_person: uuid.UUID | None,
    ) -> dict[dt.date, list[ValuedItem]]:
        result: dict[dt.date, list[ValuedItem]] = {d: [] for d in as_of_dates}
        actor = reader_for(acting_person)
        assets = [
            a
            for a in Asset.objects.filter(capitalised=True).order_by("name", "id")
            if core.can_see(actor, a)
        ]
        if not assets or not as_of_dates:
            return result
        disposed = dict(
            AssetDisposal.objects.filter(state="completed").values_list("asset_id", "disposal_date")
        )
        for asset in assets:
            gone = disposed.get(asset.id) if asset.state == "closed" else None
            if asset.state == "closed" and gone is None:
                continue
            for day in as_of_dates:
                if asset.purchase_date is not None and asset.purchase_date > day:
                    continue
                if gone is not None and day >= gone:
                    continue
                found = valuations.for_asset(asset, day)
                result[day].append(
                    valued_item(
                        module=self.module,
                        record_kind="asset",
                        record_id=asset.id,
                        kind=KIND_OF_CATEGORY.get(asset.category, Kind.OTHER_ASSET),
                        label=asset.name,
                        day=day,
                        value=found.value,
                        unknown_reason=None if found.known else UnknownReason.NO_VALUATION,
                        shares=core.shares_of(asset, day) or core.shares_of(asset),
                        viewer=acting_person,
                        fact_status=FactStatus.INFERRED,
                        estimated=True,
                        valuation_date=found.value_date,
                        valuation_source=found.source,
                        fix_link=f"/assets/{asset.id}",
                    )
                )
        return result

    def changed_since(self, as_of: dt.date, since: dt.datetime) -> list[ChangeRef]:
        rows = AssetValuation.objects.filter(created_at__gt=since, value_date__lte=as_of)
        return [
            ChangeRef("asset_valuation", str(v.id), v.value_date, v.created_at)
            for v in rows.order_by("created_at", "id")
        ]

    def coverage(self) -> CoverageDeclaration:
        return CoverageDeclaration(
            self.module, frozenset({Kind.VEHICLE, Kind.PROPERTY, Kind.OTHER_ASSET})
        )

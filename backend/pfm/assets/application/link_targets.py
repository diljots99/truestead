"""Assets, covers and claims as document link targets: invoices, warranty cards, certificates."""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from pfm.assets.application import core
from pfm.assets.infrastructure.models import Asset, AssetClaim, AssetCover
from pfm.documents.application import targets
from pfm.identity.application.membership import Actor


def _asset_visible(actor: Actor, ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
    return {a.id for a in Asset.objects.filter(id__in=list(ids)) if core.can_see(actor, a)}


class AssetTarget:
    kind = "asset"

    def exists(self, target_id: uuid.UUID) -> bool:
        return Asset.objects.filter(id=target_id).exists()

    def labels(self, target_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
        return {a.id: a.name for a in Asset.objects.filter(id__in=list(target_ids))}

    def visible_to(self, actor: Actor, target_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
        return _asset_visible(actor, target_ids)


class CoverTarget:
    kind = "asset_cover"

    def exists(self, target_id: uuid.UUID) -> bool:
        return AssetCover.objects.filter(id=target_id).exists()

    def labels(self, target_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
        return {
            c.id: f"{c.asset.name}: {c.provider}"
            for c in AssetCover.objects.filter(id__in=list(target_ids)).select_related("asset")
        }

    def visible_to(self, actor: Actor, target_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
        rows = AssetCover.objects.filter(id__in=list(target_ids)).select_related("asset")
        return {c.id for c in rows if core.can_see(actor, c.asset)}


class ClaimTarget:
    kind = "asset_claim"

    def exists(self, target_id: uuid.UUID) -> bool:
        return AssetClaim.objects.filter(id=target_id).exists()

    def labels(self, target_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
        return {
            c.id: f"Claim on {c.asset.name}"
            for c in AssetClaim.objects.filter(id__in=list(target_ids)).select_related("asset")
        }

    def visible_to(self, actor: Actor, target_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
        rows = AssetClaim.objects.filter(id__in=list(target_ids)).select_related("asset")
        return {c.id for c in rows if core.can_see(actor, c.asset)}


def register_all() -> None:
    for target in (AssetTarget(), CoverTarget(), ClaimTarget()):
        if target.kind not in targets.kinds():  # pragma: no branch
            targets.register(target)

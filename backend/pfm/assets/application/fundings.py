"""Funding links: a loan or card EMI that paid for the asset. Links only: cost is counted once,
from the purchase postings, never from the funding (R6)."""

from __future__ import annotations

import uuid

from django.db import transaction

from pfm.assets.application import audit as audit_log
from pfm.assets.application import core
from pfm.assets.infrastructure.models import Asset, AssetFunding
from pfm.audit.application.services import AuditActor
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor

KINDS = ("loan", "card_emi")


@transaction.atomic
def link(
    actor: Actor, audit: AuditActor, asset: Asset, kind: str, external_id: uuid.UUID
) -> AssetFunding:
    core.require_owner(actor)
    if kind not in KINDS:
        raise Problem("A funding is a loan or a card EMI.")
    row, created = AssetFunding.objects.get_or_create(
        asset=asset, kind=kind, external_id=external_id, defaults={"created_by": audit.actor_id}
    )
    if created:
        audit_log.record(
            audit,
            "link",
            "asset_funding",
            row.id,
            after={"kind": kind, "external_id": str(external_id)},
        )
    return row  # type: ignore[no-any-return]


def fundings_json(asset: Asset) -> list[dict[str, str]]:
    return [
        {"id": str(f.id), "kind": f.kind, "external_id": str(f.external_id)}
        for f in AssetFunding.objects.filter(asset=asset)
    ]

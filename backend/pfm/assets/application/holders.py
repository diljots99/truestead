"""Holders and responsibility: who owns the asset in law and who bears its cost (R7)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.assets.application import audit as audit_log
from pfm.assets.application import core
from pfm.assets.infrastructure.models import Asset, AssetHoldingShare, AssetHoldingVersion
from pfm.audit.application.services import AuditActor
from pfm.common import shares as share_rules
from pfm.identity.application.membership import Actor
from pfm.ledger.application import assets_port

RawShares = list[tuple[uuid.UUID, Decimal, Decimal | None]]


def default_shares(payer: uuid.UUID, acquired_for: uuid.UUID | None) -> RawShares:
    """The payer holds and bears it; bought for someone else, they hold it and the payer bears
    it (0% responsibility for the recipient)."""
    if acquired_for is None or acquired_for == payer:
        return [(payer, Decimal(100), None)]
    return [(payer, Decimal(0), Decimal(100)), (acquired_for, Decimal(100), Decimal(0))]


def _json(shares: tuple[share_rules.Share, ...]) -> list[dict[str, str]]:
    return [
        {
            "person_id": str(s.person_id),
            "legal_pct": f"{s.legal_pct}",
            "responsibility_pct": f"{s.responsibility_pct}",
        }
        for s in shares
    ]


def write_version(
    asset: Asset, raw: RawShares, effective_from: dt.date, audit: AuditActor
) -> tuple[share_rules.Share, ...]:
    shares = core.check_shares(raw)
    before = core.shares_of(asset)
    version = AssetHoldingVersion.objects.create(
        asset=asset, effective_from=effective_from, created_by=audit.actor_id
    )
    AssetHoldingShare.objects.bulk_create(
        [
            AssetHoldingShare(
                tenant_id=asset.tenant_id,
                version=version,
                person_id=s.person_id,
                legal_pct=s.legal_pct,
                responsibility_pct=s.responsibility_pct,
                created_by=audit.actor_id,
            )
            for s in shares
        ]
    )
    if asset.ledger_account_id:
        holders = {s.person_id for s in shares if s.legal_pct > 0}
        responsible = {s.person_id for s in shares if s.responsibility_pct > 0}
        assets_port.set_parties(asset.ledger_account_id, holders, responsible)
    audit_log.record(
        audit,
        "record",
        "asset_holding",
        asset.id,
        before={"shares": _json(before)},
        after={"shares": _json(shares)},
    )
    return shares


@transaction.atomic
def set_holders(
    actor: Actor,
    audit: AuditActor,
    asset: Asset,
    raw: RawShares,
    effective_from: dt.date | None = None,
) -> tuple[share_rules.Share, ...]:
    core.require_owner(actor)
    return write_version(asset, raw, effective_from or core.today(), audit)


def holders_json(asset: Asset) -> list[dict[str, Any]]:
    return [
        {
            "person_id": str(s.person_id),
            "legal_pct": f"{s.legal_pct}",
            "responsibility_pct": f"{s.responsibility_pct}",
        }
        for s in core.shares_of(asset)
    ]

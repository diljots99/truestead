"""Shared helpers for the asset services: who may touch an asset, today's date, cost, shares."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from pfm.assets.application.errors import NotYourAsset
from pfm.assets.domain.capitalise import cost_of
from pfm.assets.infrastructure.models import (
    Asset,
    AssetHoldingShare,
    AssetHoldingVersion,
    AssetPurchaseLink,
)
from pfm.common import shares as share_rules
from pfm.common.clock import get_clock, household_today
from pfm.common.problems import NotVisible, Problem
from pfm.identity.application.membership import Actor, current_tenant


def today() -> dt.date:
    return household_today(current_tenant().time_zone)


def now() -> dt.datetime:
    return get_clock().now()


def require_owner(actor: Actor) -> None:
    if not actor.is_owner:
        raise NotYourAsset("Ask the household owner to change assets.")


def latest_version(asset: Asset, on: dt.date | None = None) -> AssetHoldingVersion | None:
    qs = AssetHoldingVersion.objects.filter(asset=asset)
    if on is not None:
        qs = qs.filter(effective_from__lte=on)
    return qs.order_by("-effective_from", "-created_at").first()


def shares_of(asset: Asset, on: dt.date | None = None) -> tuple[share_rules.Share, ...]:
    version = latest_version(asset, on)
    if version is None:
        return ()
    return tuple(
        share_rules.Share(s.person_id, Decimal(s.legal_pct), Decimal(s.responsibility_pct))
        for s in AssetHoldingShare.objects.filter(version=version).order_by("person_id")
    )


def can_see(actor: Actor, asset: Asset) -> bool:
    if actor.is_owner:
        return True
    return any(s.person_id == actor.person_id for s in shares_of(asset))


def get_asset(actor: Actor, asset_id: uuid.UUID) -> Asset:
    asset: Asset | None = Asset.objects.filter(id=asset_id).first()
    if asset is None or not can_see(actor, asset):
        raise NotVisible("No such asset.")
    return asset


def purchase_links(asset: Asset) -> list[AssetPurchaseLink]:
    return list(AssetPurchaseLink.objects.filter(asset=asset).order_by("created_at"))


def cost(asset: Asset) -> Decimal:
    return cost_of((link.kind, Decimal(link.amount)) for link in purchase_links(asset))


def linked_to_line(line_id: uuid.UUID) -> Decimal:
    """Net of reversals, across every asset: what of one purchase line is already moved."""
    total = Decimal(0)
    rows = AssetPurchaseLink.objects.filter(source_line_id=line_id)
    for link in rows:
        total += -Decimal(link.amount) if link.kind == "reversal" else Decimal(link.amount)
    return total


def linked_to_lines(line_ids: list[uuid.UUID]) -> dict[uuid.UUID, Decimal]:
    """`linked_to_line` for many lines in one query (lines with no link are left out)."""
    total: dict[uuid.UUID, Decimal] = {}
    for link in AssetPurchaseLink.objects.filter(source_line_id__in=line_ids):
        amount = -Decimal(link.amount) if link.kind == "reversal" else Decimal(link.amount)
        total[link.source_line_id] = total.get(link.source_line_id, Decimal(0)) + amount
    return total


def check_shares(
    raw: list[tuple[uuid.UUID, Decimal, Decimal | None]],
) -> tuple[share_rules.Share, ...]:
    shares = share_rules.with_default_responsibility(raw)
    try:
        share_rules.validate_shares(shares)
    except share_rules.ShareError as exc:
        raise Problem(str(exc), code=exc.code, **exc.details) from exc
    return shares


def my_cost(
    asset: Asset, actor_person: uuid.UUID | None, basis: str = "responsibility"
) -> Decimal | None:
    """The viewer's part of the cost, or None when they hold no share on that basis."""
    from pfm.common.money import Money

    shares = shares_of(asset)
    if not shares:
        return None  # pragma: no cover
    allocation = share_rules.allocate_balance(Money(cost(asset), "INR"), shares, basis)
    part = allocation.amounts.get(actor_person) if actor_person else None
    return None if part is None else part.amount

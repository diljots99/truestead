"""Unlisted shares and other manual holdings: at cost, or an owner valuation labelled Inferred."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pfm.audit.application.services import AuditActor
from pfm.identity.application.membership import Actor
from pfm.investments.application import holdings, shares, stated_values
from pfm.investments.infrastructure.models import Holding, StatedValue


def create(
    actor: Actor,
    audit: AuditActor,
    *,
    kind: str,
    name: str,
    holders: list[shares.RawShare],
    effective_from: dt.date,
    terms: dict[str, object] | None = None,
) -> Holding:
    custom_kind = {"unlisted_share": "unlisted_share", "other_manual": "other_manual"}.get(kind)
    spec = holdings.HoldingSpec(
        kind=kind,
        display_name=name,
        shares=holders,
        effective_from=effective_from,
        custom=holdings.CustomSpec(custom_kind or kind, name, dict(terms or {})),
    )
    return holdings.create_holding(actor, audit, spec)


def owner_valuation(
    audit: AuditActor, holding: Holding, as_of: dt.date, amount: Decimal, basis: str
) -> StatedValue:
    """An owner estimate: labelled so, with its basis, never presented as a market price."""
    return stated_values.record(audit, holding, as_of, amount, "owner_estimate", basis_note=basis)

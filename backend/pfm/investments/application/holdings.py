"""Holding create, read, close (FR-001, FR-031). A holding is backed by one ledger asset account
that carries its cost; nothing else about its value is stored."""

from __future__ import annotations

import datetime as dt
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.ids import uuid7
from pfm.identity.application.membership import Actor
from pfm.investments.application import identifiers, shares
from pfm.investments.application.errors import InvalidHolding, UnknownHolding
from pfm.investments.domain import fx
from pfm.investments.infrastructure.models import (
    CustomInstrument,
    Holding,
    Instrument,
    InvestmentTransaction,
)
from pfm.investments.infrastructure.models.holdings import CUSTOM_KINDS, HOLDING_KINDS
from pfm.ledger.application import investments_port as ledger

KIND_INSTRUMENTS = {
    "mutual_fund": {"mf_scheme"},
    "stock": {"stock"},
    "etf": {"etf"},
    "sgb": {"sgb_series"},
    "nps": {"nps_scheme"},
    "bond": {"bond"},
    "reit_invit": {"reit", "invit"},
    "crypto": {"crypto_asset"},
    "foreign_stock_etf": {"foreign_stock", "foreign_etf"},
    "digital_metal": {"bullion_rate_basis"},
}
CUSTOM_FOR_KIND = {
    "p2p": {"p2p_loan", "invoice_discounting"},
    "post_office": {"post_office_scheme"},
    "unlisted_share": {"unlisted_share"},
    "other_manual": {"other_manual"},
}
NO_INSTRUMENT_KINDS = {"physical_metal", "epf", "ppf"}
AUTO_CUSTOM_KINDS = {"epf", "ppf"}  # described by a placeholder custom row, never by the owner


@dataclass(frozen=True)
class CustomSpec:
    kind: str
    name: str
    terms: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class HoldingSpec:
    kind: str
    display_name: str
    shares: Sequence[shares.RawShare]
    effective_from: dt.date
    currency: str = "INR"
    instrument_id: uuid.UUID | None = None
    custom: CustomSpec | None = None
    identifier: str | None = None
    identifier_kind: str | None = None
    tier: str | None = None
    ledger_treatment: str = "ledger_started"
    foreign_asset: bool | None = None


def get_holding(actor: Actor, holding_id: uuid.UUID) -> Holding:
    """A holding the member may see: the owner sees all, a member those whose account they are
    linked to (the ledger decides)."""
    holding: Holding | None = Holding.objects.filter(id=holding_id).first()
    visible = ledger.visible_ledger_ids(actor)
    if holding is None or (visible is not None and holding.ledger_account_id not in visible):
        raise UnknownHolding("No such holding.")
    return holding


def visible_holdings(actor: Actor, *, include_closed: bool = True) -> list[Holding]:
    qs = Holding.objects.all().order_by("display_name", "id")
    if not include_closed:
        qs = qs.filter(state="active")
    visible = ledger.visible_ledger_ids(actor)
    rows = list(qs)
    return rows if visible is None else [h for h in rows if h.ledger_account_id in visible]


def _resolve_instrument(spec: HoldingSpec) -> tuple[Instrument | None, CustomInstrument | None]:
    if spec.kind not in HOLDING_KINDS:
        raise InvalidHolding(f"Unknown kind of holding: {spec.kind}.")
    if spec.kind in NO_INSTRUMENT_KINDS:
        if spec.instrument_id or spec.custom:
            raise InvalidHolding("This kind of holding has no instrument.")
        if spec.kind in AUTO_CUSTOM_KINDS:
            custom, _ = CustomInstrument.objects.get_or_create(
                name=spec.display_name,
                defaults={"kind": "other_manual", "currency": spec.currency, "terms": {}},
            )
            return None, custom
        return None, None
    if spec.kind in KIND_INSTRUMENTS:
        instrument = Instrument.objects.filter(id=spec.instrument_id).first()  # type: ignore[misc]
        if instrument is None or instrument.kind not in KIND_INSTRUMENTS[spec.kind]:
            raise InvalidHolding("Pick an instrument that matches the kind of holding.")
        return instrument, None
    if spec.custom is None or spec.custom.kind not in CUSTOM_FOR_KIND.get(spec.kind, set()):
        raise InvalidHolding("Describe the instrument for this kind of holding.")
    if spec.custom.kind not in CUSTOM_KINDS:
        raise InvalidHolding("Unknown custom instrument kind.")
    custom, _ = CustomInstrument.objects.get_or_create(
        name=spec.custom.name,
        defaults={"kind": spec.custom.kind, "currency": spec.currency, "terms": spec.custom.terms},
    )
    return None, custom


@transaction.atomic
def create_holding(actor: Actor, audit: AuditActor, spec: HoldingSpec) -> Holding:
    instrument, custom = _resolve_instrument(spec)
    if instrument is not None and instrument.currency != spec.currency:
        raise InvalidHolding("The holding's currency must match its instrument's currency.")
    if spec.tier is not None and spec.kind != "nps":
        raise InvalidHolding("A tier applies to NPS holdings only.")
    holding_id = uuid7()
    backing = ledger.create_backing_account(
        name=spec.display_name, type="asset", currency=spec.currency, external_ref=holding_id
    )
    foreign = (
        spec.foreign_asset
        if spec.foreign_asset is not None
        else bool(instrument and fx.is_foreign(instrument.currency, instrument.exchange))
    )
    holding = Holding(
        id=holding_id,
        kind=spec.kind,
        instrument_id=instrument.id if instrument else None,
        custom_instrument=custom,
        display_name=spec.display_name,
        currency=spec.currency,
        ledger_account_id=backing.id,
        tier=spec.tier,
        foreign_asset=foreign,
        ledger_treatment=spec.ledger_treatment,
        created_by=audit.actor_id,
    )
    if spec.identifier:
        identifiers.protect_onto(holding, spec.identifier, spec.identifier_kind or "folio")
        clash = Holding.objects.filter(
            account_ref_blind_index=holding.account_ref_blind_index,
            instrument_id=holding.instrument_id,
        ).exists()
        if clash:
            raise InvalidHolding("This folio or account is already recorded for that instrument.")
    holding.save(force_insert=True)
    shares.add_version(actor, audit, holding, spec.effective_from, spec.shares)
    record_audit(
        audit,
        "create",
        "investment_holding",
        holding.id,
        after={
            "kind": holding.kind,
            "name": holding.display_name,
            "currency": holding.currency,
            "last4": holding.account_ref_last4,
        },
    )
    return holding


@transaction.atomic
def close_holding(audit: AuditActor, holding: Holding, quantity_now: Decimal) -> Holding:
    """Close a holding whose units reached zero. History stays."""
    if quantity_now != 0:
        raise InvalidHolding("A holding with units left can't be closed.")
    holding.state = "closed"
    holding.save(update_fields=["state"])
    ledger.close_account_if_empty(holding.ledger_account_id)
    record_audit(audit, "close", "investment_holding", holding.id)
    return holding


def set_foreign_flag(audit: AuditActor, holding: Holding, foreign: bool) -> Holding:
    before = holding.foreign_asset
    holding.foreign_asset = foreign
    holding.save(update_fields=["foreign_asset"])
    record_audit(
        audit,
        "foreign_flag",
        "investment_holding",
        holding.id,
        before={"foreign_asset": before},
        after={"foreign_asset": foreign},
    )
    return holding


def transactions_of(holding: Holding) -> list[InvestmentTransaction]:
    return list(
        InvestmentTransaction.objects.filter(holding=holding).order_by(
            "trade_date", "sequence", "id"
        )
    )

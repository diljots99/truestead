"""Register an asset from a purchase, an opening cost, a loan disbursal or as warranty-only (US1).

One transaction: the asset row, its holders, the ledger account, the linked reclassification(s),
cost components, funding links and the audit record. Cost is never a column: it is the sum of the
purchase links. The original purchase entry is never edited (FR-002)."""

from __future__ import annotations

import datetime as dt
import functools
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from django.db import transaction

from pfm.assets.application import audit as audit_log
from pfm.assets.application import core, fundings, holders
from pfm.assets.application.errors import GoldBelongsInInvestments
from pfm.assets.domain import reference
from pfm.assets.domain.capitalise import (
    CapitaliseError,
    capitalisable_remaining,
    check_amount,
    check_components,
)
from pfm.assets.infrastructure.models import (
    Asset,
    AssetCostComponent,
    AssetPurchaseLink,
    AssetSuggestion,
    PropertyDetails,
    VehicleDetails,
)
from pfm.audit.application.services import AuditActor
from pfm.common import fieldcrypt
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import assets_port

MODES = ("from_purchase", "opening", "warranty_only", "loan_disbursal")
SERIAL_PURPOSE = "asset-serial"


@dataclass
class PurchaseInput:
    line_id: uuid.UUID
    amount: Decimal | None = None  # None: everything still free


@dataclass
class NewAsset:
    mode: str
    name: str
    category: str
    brand: str | None = None
    model: str | None = None
    serial_number: str | None = None
    purchase_date: dt.date | None = None
    seller: str | None = None
    location_note: str | None = None
    notes: str | None = None
    purchases: list[PurchaseInput] = field(default_factory=list)
    opening_cost: Decimal | None = None
    opening_date: dt.date | None = None
    components: list[tuple[str, Decimal, str | None]] = field(default_factory=list)
    holders: holders.RawShares | None = None
    acquired_for_person_id: uuid.UUID | None = None
    gold_jewellery: bool = False
    fundings: list[tuple[str, uuid.UUID]] = field(default_factory=list)


def as_problem(exc: CapitaliseError) -> Problem:
    return Problem(str(exc), code=exc.code)


def seal_serial(asset: Asset, serial: str | None) -> None:
    if serial and serial.strip():
        value = serial.strip()
        asset.serial_number_enc = fieldcrypt.seal(SERIAL_PURPOSE, value)
        asset.serial_last4 = value[-4:]
        asset.serial_blind_index = fieldcrypt.blind_index(SERIAL_PURPOSE, value)


def link_purchases(
    actor: Actor,
    audit: AuditActor,
    asset: Asset,
    purchases: list[PurchaseInput],
    kind_for_loan: bool = False,
) -> list[AssetPurchaseLink]:
    """Capitalise each line (all of it, or the part named) into the asset's account."""
    out: list[AssetPurchaseLink] = []
    seen: set[uuid.UUID] = set()
    for item in purchases:
        if item.line_id in seen:
            raise Problem(
                "A purchase line can be listed once; give the whole amount you want moved."
            )
        seen.add(item.line_id)
        line = assets_port.get_line(actor, item.line_id)
        if line.settled:
            raise Problem("This purchase was corrected or reversed. Choose the replacement.")
        remaining = capitalisable_remaining(line.amount, [core.linked_to_line(line.line_id)])
        try:
            amount = check_amount(item.amount if item.amount is not None else remaining, remaining)
        except CapitaliseError as exc:
            raise as_problem(exc) from exc
        assert asset.ledger_account_id is not None
        entry_id = assets_port.capitalise_line(
            actor,
            audit,
            line.line_id,
            asset.ledger_account_id,
            amount,
            f"Registered as asset {asset.name}",
            already_moved=functools.partial(core.linked_to_line, line.line_id),
        )
        out.append(
            AssetPurchaseLink.objects.create(
                asset=asset,
                kind="loan_clearing" if line.is_pending else "reclassification",
                source_line_id=line.line_id,
                source_entry_id=line.entry_id,
                posting_entry_id=entry_id,
                amount=amount,
                created_by=audit.actor_id,
            )
        )
        AssetSuggestion.objects.filter(line_id=line.line_id, state__in=["open", "stale"]).update(
            state="accepted", asset_id=asset.id
        )
    return out


def replace_components(
    asset: Asset, comps: list[tuple[str, Decimal, str | None]], audit: AuditActor
) -> None:
    total = core.cost(asset)
    try:
        check_components([(k, a) for k, a, _ in comps], total)
    except CapitaliseError as exc:
        raise as_problem(exc) from exc
    before = [(c.kind, str(c.amount)) for c in AssetCostComponent.objects.filter(asset=asset)]
    AssetCostComponent.objects.filter(asset=asset).delete()
    AssetCostComponent.objects.bulk_create(
        [
            AssetCostComponent(
                tenant_id=asset.tenant_id,
                asset=asset,
                kind=k,
                amount=a,
                note=n,
                created_by=audit.actor_id,
            )
            for k, a, n in comps
        ]
    )
    audit_log.record(
        audit,
        "record",
        "asset_components",
        asset.id,
        before=before,
        after=[(k, str(a)) for k, a, _ in comps],
    )


def _check_new(data: NewAsset, today: dt.date) -> None:
    if data.mode not in MODES:
        raise Problem(f"Registration mode must be one of {', '.join(MODES)}.")
    if data.category not in reference.CATEGORIES:
        raise Problem("Choose a kind of asset.")
    if not data.name.strip():
        raise Problem("Give the asset a name.")
    if data.gold_jewellery or reference.looks_like_gold(data.name):
        raise GoldBelongsInInvestments(
            "Gold and silver jewellery is tracked under investments, where it is priced by weight "
            "and purity. Add it there.",
            link="/investments",
        )
    if data.purchase_date and data.purchase_date > today:
        raise Problem("The purchase date can't be in the future.")
    if data.mode in ("from_purchase", "loan_disbursal") and not data.purchases:
        raise Problem("Choose the purchase to register.")
    if data.mode == "opening" and (not data.opening_cost or data.opening_cost <= 0):
        raise Problem("Enter what the asset cost.")
    if data.mode == "warranty_only" and (data.purchases or data.opening_cost or data.components):
        raise Problem("A warranty-only record has no cost.")


@transaction.atomic
def register(actor: Actor, audit: AuditActor, data: NewAsset) -> Asset:
    core.require_owner(actor)
    today = core.today()
    _check_new(data, today)
    capitalised = data.mode != "warranty_only"
    purchase_date = data.purchase_date
    if purchase_date is None and data.purchases:
        purchase_date = assets_port.get_line(actor, data.purchases[0].line_id).entry_date
    if purchase_date is None and data.mode == "opening":
        purchase_date = data.opening_date
    asset = Asset(
        category=data.category,
        name=data.name.strip(),
        brand=data.brand,
        model=data.model,
        purchase_date=purchase_date,
        seller=data.seller,
        location_note=data.location_note,
        notes=data.notes,
        capitalised=capitalised,
        cost_source=(
            {
                "from_purchase": "purchase_transaction",
                "loan_disbursal": "loan_disbursal",
                "opening": "owner_entered",
            }.get(data.mode)
        ),
        acquired_for_person_id=data.acquired_for_person_id,
        created_by=audit.actor_id,
    )
    seal_serial(asset, data.serial_number)
    raw = data.holders or holders.default_shares(actor.person_id, data.acquired_for_person_id)
    shares = core.check_shares(raw)  # fail before anything is posted
    if capitalised:
        asset.ledger_account_id = assets_port.create_asset_account(
            name=f"Asset: {asset.name}",
            external_ref=asset.id,
            holders={s.person_id for s in shares if s.legal_pct > 0},
            responsible={s.person_id for s in shares if s.responsibility_pct > 0},
        )
    asset.save()
    start = purchase_date or data.opening_date or today
    holders.write_version(asset, raw, start, audit)
    if data.mode == "opening":
        assert data.opening_cost is not None and asset.ledger_account_id is not None
        as_of = data.opening_date or purchase_date or today
        entry_id = assets_port.post_opening(
            actor, asset.ledger_account_id, as_of, data.opening_cost, audit
        )
        AssetPurchaseLink.objects.create(
            asset=asset,
            kind="opening_balance",
            posting_entry_id=entry_id,
            amount=data.opening_cost,
            created_by=audit.actor_id,
        )
    elif capitalised:
        link_purchases(actor, audit, asset, data.purchases)
    if data.components:
        replace_components(asset, data.components, audit)
    for kind, external_id in data.fundings:
        fundings.link(actor, audit, asset, kind, external_id)
    _default_details(asset)
    audit_log.record(
        audit,
        "create",
        "asset",
        asset.id,
        after={
            "mode": data.mode,
            "category": asset.category,
            "name": asset.name,
            "cost": str(core.cost(asset)),
        },
    )
    return asset


def _default_details(asset: Asset) -> None:
    if asset.category == "vehicle":
        VehicleDetails.objects.get_or_create(asset=asset, defaults={"created_by": asset.created_by})
    if asset.category == "property":
        PropertyDetails.objects.get_or_create(
            asset=asset, defaults={"created_by": asset.created_by}
        )


@transaction.atomic
def add_purchases(
    actor: Actor,
    audit: AuditActor,
    asset: Asset,
    purchases: list[PurchaseInput],
    components: list[tuple[str, Decimal, str | None]] | None = None,
) -> Asset:
    """Capitalise a warranty-only asset, or add a further purchase (delivery, installation)."""
    core.require_owner(actor)
    if asset.state != "active":
        raise Problem("A closed asset can't take more cost.")
    if not purchases:
        raise Problem("Choose the purchase to add.")
    if not asset.capitalised:
        shares = core.shares_of(asset)
        asset.ledger_account_id = assets_port.create_asset_account(
            name=f"Asset: {asset.name}",
            external_ref=asset.id,
            holders={s.person_id for s in shares if s.legal_pct > 0},
            responsible={s.person_id for s in shares if s.responsibility_pct > 0},
        )
        asset.capitalised = True
        asset.cost_source = "purchase_transaction"
        asset.save()
    link_purchases(actor, audit, asset, purchases)
    if components is not None:
        replace_components(asset, components, audit)
    elif AssetCostComponent.objects.filter(asset=asset).exists():  # pragma: no branch
        raise Problem(
            "This asset lists its cost parts: send them again so they add up.",
            code="components_mismatch",
        )
    audit_log.record(audit, "capitalise", "asset", asset.id, after={"cost": str(core.cost(asset))})
    return asset

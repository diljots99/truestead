"""Physical and digital metal, SGB terms and interest, pledges (FR-016, FR-022, FR-023).

A metal item is a holding with no instrument, described by a `MetalItem`. Value is metal content
only (making charges stay in cost). A pledged item cannot be sold, transferred or deleted.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.money import Money
from pfm.identity.application.membership import Actor
from pfm.investments.application import holdings, ports
from pfm.investments.application.errors import InvalidHolding, ItemPledged
from pfm.investments.domain.lots import money4
from pfm.investments.domain.metals import PledgeError, guard_sale
from pfm.investments.infrastructure.models import MetalItem, PledgeLink
from pfm.ledger.application import investments_port as ledger


def create_item(
    actor: Actor,
    audit: AuditActor,
    *,
    metal: str,
    description: str,
    weight_grams: Decimal,
    purity: str,
    holders: list[tuple[uuid.UUID, Decimal, Decimal | None]],
    effective_from: dt.date,
    purchase_date: dt.date | None = None,
    cost: Decimal | None = None,
    making_charges: Decimal | None = None,
    invoice_document_id: uuid.UUID | None = None,
    purity_per_mille: int | None = None,
    location_note: str | None = None,
) -> MetalItem:
    if metal not in ("gold", "silver"):
        raise InvalidHolding("The metal is gold or silver.")
    if weight_grams <= 0:
        raise InvalidHolding("The weight must be above zero.")
    if making_charges is not None and cost is not None and making_charges > cost:
        raise InvalidHolding("Making charges are part of the cost, so they cannot exceed it.")
    with transaction.atomic():
        holding = holdings.create_holding(
            actor,
            audit,
            holdings.HoldingSpec(
                kind="physical_metal",
                display_name=description,
                shares=holders,
                effective_from=effective_from,
            ),
        )
        item = MetalItem.objects.create(
            holding=holding,
            metal=metal,
            description=description,
            weight_grams=weight_grams,
            purity=purity,
            purity_per_mille=purity_per_mille,
            purchase_date=purchase_date,
            cost=cost,
            making_charges=making_charges,
            invoice_document_id=invoice_document_id,
            location_note=location_note,
            created_by=audit.actor_id,
        )
        if cost is not None and purchase_date is not None:
            ledger.post_event(
                "investment_purchase",
                on=purchase_date,
                description=f"{description}: purchase",
                ctx=ledger.context(audit, "metal purchase"),
                cost=Money(money4(cost), holding.currency),
                holding=holding.ledger_account_id,
                transit="SYS-INVEST-TRANSIT",
            )
    return item  # type: ignore[no-any-return]


def open_pledge(item: MetalItem) -> PledgeLink | None:
    for pledge in PledgeLink.objects.filter(metal_item=item, closes_pledge__isnull=True):
        if not PledgeLink.objects.filter(closes_pledge=pledge).exists():
            return pledge  # type: ignore[no-any-return]
    return None


def is_pledged(item: MetalItem) -> bool:
    return open_pledge(item) is not None


def pledge(
    audit: AuditActor, item: MetalItem, loan_id: uuid.UUID, from_date: dt.date
) -> PledgeLink:
    if ports.loans().loan_summary(loan_id) is None:
        raise InvalidHolding("No such loan.")
    if is_pledged(item):
        raise ItemPledged("This item is already pledged.")
    row = PledgeLink.objects.create(
        metal_item=item, loan_id=loan_id, from_date=from_date, created_by=audit.actor_id
    )
    record_audit(audit, "pledge", "investment_metal_item", item.id, after={"loan": str(loan_id)})
    return row  # type: ignore[no-any-return]


def release(audit: AuditActor, item: MetalItem, on: dt.date) -> PledgeLink:
    current = open_pledge(item)
    if current is None:
        raise InvalidHolding("This item is not pledged.")
    row = PledgeLink.objects.create(
        metal_item=item,
        loan_id=current.loan_id,
        from_date=current.from_date,
        to_date=on,
        closes_pledge=current,
        created_by=audit.actor_id,
    )
    record_audit(
        audit, "release_pledge", "investment_metal_item", item.id, after={"on": on.isoformat()}
    )
    return row  # type: ignore[no-any-return]


def sell(
    actor: Actor, audit: AuditActor, item: MetalItem, on: dt.date, proceeds: Decimal
) -> MetalItem:
    """Sell an item: refused while pledged. Cost leaves the holding, the gain is realised."""
    try:
        guard_sale(is_pledged(item))
    except PledgeError as exc:
        raise ItemPledged(str(exc)) from exc
    if item.sold_at is not None:
        raise InvalidHolding("This item was already sold.")
    holding = item.holding
    cost = item.cost or Decimal(0)
    ledger.post_event(
        "investment_sale",
        on=on,
        description=f"{item.description}: sale",
        ctx=ledger.context(audit, "metal sale"),
        proceeds=Money(money4(proceeds), holding.currency),
        cost=Money(money4(cost), holding.currency),
        holding=holding.ledger_account_id,
        transit="SYS-INVEST-TRANSIT",
        gain_account="SYS-REALISED-GAIN",
    )
    item.sold_at = on
    item.save(update_fields=["sold_at"])
    record_audit(audit, "sell", "investment_metal_item", item.id, after={"on": on.isoformat()})
    return item


# ----------------------------------------------------------------- loans port for F05 (R14)


def pledge_items(
    audit: AuditActor, loan_id: uuid.UUID, item_ids: list[uuid.UUID], from_date: dt.date
) -> list[uuid.UUID]:
    created: list[uuid.UUID] = []
    for item in MetalItem.objects.filter(id__in=item_ids):
        created.append(pledge(audit, item, loan_id, from_date).id)
    return created


def release_pledge(audit: AuditActor, loan_id: uuid.UUID, on: dt.date) -> int:
    count = 0
    for item in MetalItem.objects.filter(pledges__loan_id=loan_id).distinct():
        current = open_pledge(item)
        if current is not None and current.loan_id == loan_id:
            release(audit, item, on)
            count += 1
    return count


def pledge_status(loan_id: uuid.UUID) -> list[uuid.UUID]:
    return [
        item.id
        for item in MetalItem.objects.filter(pledges__loan_id=loan_id).distinct()
        if (p := open_pledge(item)) is not None and p.loan_id == loan_id
    ]

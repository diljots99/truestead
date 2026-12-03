"""Quantity discrepancies between a statement and the replayed position (FR-007).

A difference opens a `HoldingDiscrepancy`; the platform never adjusts quantity by itself. The owner
resolves it by recording the missing transaction, or by saying the statement is wrong, or dismisses
it with a reason.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import NotVisible, Problem
from pfm.investments.application import transactions as txns
from pfm.investments.domain.gates import _at
from pfm.investments.domain.replay import replay
from pfm.investments.infrastructure.models import Holding, HoldingDiscrepancy, InvestmentTransaction

RESOLUTIONS = ("resolved_by_transaction", "statement_wrong", "dismissed_with_reason")


def open_if_different(
    audit: AuditActor,
    holding: Holding,
    as_of: dt.date,
    statement_quantity: Decimal,
    decimals: int,
    document_id: uuid.UUID | None = None,
) -> HoldingDiscrepancy | None:
    """Compare at the registrar's decimals; open a discrepancy only when they differ."""
    rows = [
        txns.to_txn(r)
        for r in InvestmentTransaction.objects.filter(holding=holding, trade_date__lte=as_of)
    ]
    held = replay(rows).quantity
    if _at(held, decimals) == _at(statement_quantity, decimals):
        return None
    existing = HoldingDiscrepancy.objects.filter(
        holding=holding, as_of=as_of, status="open", statement_quantity=statement_quantity
    ).first()
    if existing is not None:
        return existing  # type: ignore[no-any-return]
    row = HoldingDiscrepancy.objects.create(
        holding=holding,
        source_document_id=document_id,
        as_of=as_of,
        statement_quantity=statement_quantity,
        platform_quantity=held,
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "discrepancy_open",
        "investment_holding",
        holding.id,
        after={"statement": f"{statement_quantity:f}", "platform": f"{held:f}"},
    )
    return row  # type: ignore[no-any-return]


@transaction.atomic
def resolve(
    audit: AuditActor, discrepancy: HoldingDiscrepancy, status: str, note: str | None
) -> HoldingDiscrepancy:
    if status not in RESOLUTIONS:
        raise Problem(f"Resolve it as one of {', '.join(RESOLUTIONS)}.")
    if discrepancy.status != "open":
        raise Problem("This difference is already resolved.")
    if status != "resolved_by_transaction" and not (note or "").strip():
        raise Problem("Say why, in a short note.")
    discrepancy.status = status
    discrepancy.resolution_note = (note or "").strip() or None
    discrepancy.save(update_fields=["status", "resolution_note"])
    record_audit(
        audit,
        "discrepancy_resolve",
        "investment_discrepancy",
        discrepancy.id,
        after={"status": status},
    )
    return discrepancy


def get(discrepancy_id: uuid.UUID) -> HoldingDiscrepancy:
    row: HoldingDiscrepancy | None = HoldingDiscrepancy.objects.filter(id=discrepancy_id).first()
    if row is None:
        raise NotVisible("No such discrepancy.")
    return row


def matches_statement(holding: Holding) -> bool:
    """A holding with an open discrepancy is never shown as matching its statement."""
    return not HoldingDiscrepancy.objects.filter(holding=holding, status="open").exists()

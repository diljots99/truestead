"""Apply a confirmed statement: record each transaction once, open discrepancies for holdings
whose statement quantity differs from the replayed position (FR-006, FR-007)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from pfm.audit.application.services import AuditActor
from pfm.identity.application.membership import owner_actor
from pfm.ingestion.application.kinds import Extraction
from pfm.investments.application import discrepancies
from pfm.investments.application import transactions as txns
from pfm.investments.application.imports import service
from pfm.investments.application.imports.holdings_compare import compare_sections


def _charges(row: dict[str, Any]) -> tuple[txns.ChargeInput, ...]:
    """Stamp duty a statement shows beside a purchase goes into its cost."""
    if not row.get("stamp_duty"):
        return ()
    return (txns.ChargeInput("stamp_duty", Decimal(str(row["stamp_duty"]))),)


def apply(kind: str, extracted: Extraction, import_id: uuid.UUID) -> None:
    actor = owner_actor()  # the system acts for the household owner on a confirmed import
    if actor is None:
        return
    audit = AuditActor("user", str(actor.user_id), "ingestion", str(import_id))
    by_ref = service.holdings_by_ref()
    for row in extracted.fields.get("transactions", []):
        holding = by_ref.get(str(row["holding_ref"]))
        if holding is None:
            continue  # an unknown folio is left for the owner to map, never guessed
        key = service.key_for(str(row["holding_ref"]), row)
        txns.record(
            actor,
            audit,
            holding,
            txns.TxnInput(
                str(row["type"]),
                dt.date.fromisoformat(str(row["trade_date"])),
                quantity=None if row.get("quantity") is None else Decimal(str(row["quantity"])),
                price=None if row.get("price") is None else Decimal(str(row["price"])),
                gross_amount=None
                if row.get("gross_amount") is None
                else Decimal(str(row["gross_amount"])),
                charges=_charges(row),
                natural_key=key,
                source=txns.SourceInfo(import_id=import_id, reader_id=kind),
                fact_status="Verified",
            ),
        )
    compare_sections(audit, by_ref, extracted.fields.get("sections", []), discrepancies)


__all__: list[Any] = ["apply"]

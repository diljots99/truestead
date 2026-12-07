"""Tax already paid: TDS by source (de-duplicated across Form 16, AIS and module sources),
advance tax and self-assessment payments (counted only when matched to a ledger transaction)."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from pfm.audit.application.services import AuditActor
from pfm.identity.application.membership import Actor
from pfm.tax.application import access, auditing, errors
from pfm.tax.application.ports import Ports, TaxDeducted, get_ports
from pfm.tax.application.present import ESTIMATE_LABEL, money, money_req
from pfm.tax.domain.types import ZERO, SourceRef
from pfm.tax.infrastructure import models as m

PRIORITY = {"form16": 0, "ais": 1, "ledger": 2, "deposits": 3, "investments": 3}
PAYMENT_KINDS = {"advance_tax", "self_assessment", "tds_other"}
KIND_FOR_PAYMENT = {
    "advance_tax": "advance_tax",
    "self_assessment": "self_assessment",
    "tds_other": "tds_other",
}


@dataclass(frozen=True)
class PaidLine:
    kind: str
    source_label: str
    amount: Decimal
    status: str
    source_refs: tuple[SourceRef, ...]


def dedupe_tds(rows: list[TaxDeducted]) -> list[TaxDeducted]:
    """The same deduction reported by several sources counts once, from the best source."""
    best: dict[str, TaxDeducted] = {}
    for row in rows:
        current = best.get(row.dedupe_key)
        if current is None or PRIORITY.get(row.source, 9) < PRIORITY.get(current.source, 9):
            best[row.dedupe_key] = row
    return list(best.values())


def ref_key(ref: SourceRef) -> str:
    return f"{ref.module}:{ref.kind}:{ref.id}"


def matched_payments(
    person_id: uuid.UUID, fy: int, ports: Ports
) -> list[tuple[m.Payment, Decimal, dt.date]]:
    """Payments whose ledger transaction still resolves (a payment counts only when matched)."""
    out = []
    for p in m.Payment.objects.filter(person_id=person_id, financial_year=fy):
        entry = ports.ledger.entry(
            SourceRef(**{k: p.ledger_entry_ref[k] for k in ("module", "kind", "id")})
        )
        if entry is not None:
            out.append((p, entry.amount, entry.posted_on))
    return out


def paid_lines(
    person_id: uuid.UUID, fy: int, tds: list[TaxDeducted], ports: Ports | None = None
) -> list[PaidLine]:
    ports = ports or get_ports()
    lines = [
        PaidLine(
            t.kind,
            t.source_label,
            t.amount,
            "verified" if t.source in ("form16", "ais") else "derived",
            t.source_refs,
        )
        for t in dedupe_tds(tds)
    ]
    for p, amount, _ in matched_payments(person_id, fy, ports):
        kind = KIND_FOR_PAYMENT[p.kind] if p.kind != "tds_other" else "tds_other"
        lines.append(
            PaidLine(
                kind,
                p.kind.replace("_", " ").capitalize(),
                amount,
                "derived",
                (SourceRef(**{k: p.ledger_entry_ref[k] for k in ("module", "kind", "id")}),),
            )
        )
    return lines


def total(lines: list[PaidLine]) -> Decimal:
    return sum((x.amount for x in lines), ZERO)


def paid_json(lines: list[PaidLine], liability: Decimal, regime: str) -> dict[str, Any]:
    paid = total(lines)
    left = liability - paid
    return {
        "lines": [
            {
                "kind": x.kind,
                "source_label": x.source_label,
                "amount": money_req(x.amount),
                "status": x.status,
                "source_refs": [r.as_dict() for r in x.source_refs],
            }
            for x in lines
        ],
        "total_paid": money_req(paid),
        "estimated_liability": money_req(liability),
        "regime_used": regime,
        "remaining_or_refund": money_req(abs(left)),
        "is_refund": left < 0,
        "label": ESTIMATE_LABEL,
    }


def classify(
    actor: Actor, audit: AuditActor, person_id: uuid.UUID, fy: int, data: dict[str, Any]
) -> tuple[m.Payment, Decimal]:
    access.require_view(actor, person_id)
    ports = get_ports()
    kind = data.get("kind")
    if kind not in PAYMENT_KINDS:
        raise errors.Invalid("Choose advance tax, self-assessment or other tax deducted.")
    raw = data.get("ledger_entry_ref") or {}
    try:
        ref = SourceRef(raw["module"], raw["kind"], str(raw["id"]), raw.get("label", ""))
    except KeyError as exc:
        raise errors.Invalid("Say which ledger transaction was the payment.") from exc
    entry = ports.ledger.entry(ref)
    if entry is None:
        raise errors.Invalid("That transaction is not in your ledger.")
    if m.Payment.objects.filter(ledger_entry_key=ref_key(ref)).exists():
        raise errors.Conflict("That transaction is already classified as a tax payment.")
    instalment = None
    if data.get("instalment_id"):
        instalment = m.AdvanceInstalment.objects.filter(
            id=data["instalment_id"], person_id=person_id
        ).first()
        if instalment is None:
            raise errors.NotFound("That instalment does not exist.")
    row = m.Payment.objects.create(
        person_id=person_id,
        financial_year=fy,
        kind=kind,
        ledger_entry_ref=ref.as_dict(),
        ledger_entry_key=ref_key(ref),
        challan_document_id=data.get("challan_document_id"),
        instalment=instalment,
        created_by=str(audit.actor_id),
    )
    auditing.write(
        audit,
        "tax.payment",
        "tax_payment",
        row.id,
        None,
        {"id": str(row.id), "kind": kind, "financial_year": fy},
    )
    return row, entry.amount


def payment_json(row: m.Payment, amount: Decimal) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "kind": row.kind,
        "ledger_entry_ref": row.ledger_entry_ref,
        "challan_document_id": str(row.challan_document_id) if row.challan_document_id else None,
        "instalment_id": str(row.instalment_id) if row.instalment_id else None,
        "amount": money(amount),
    }

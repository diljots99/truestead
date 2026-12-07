"""Owner-entered figures with no source (provisional salary, other and business income, losses
carried forward, exemption inputs, landlord). Append-only versions; an edit supersedes."""

from __future__ import annotations

import re
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from pfm.audit.application.services import AuditActor
from pfm.common import fieldcrypt
from pfm.identity.application.membership import Actor
from pfm.tax.application import access, auditing, documents, errors
from pfm.tax.application.present import money
from pfm.tax.infrastructure import models as m

KINDS = {
    "gross_salary",
    "other_income",
    "business_income",
    "loss_carry_forward",
    "exemption_input",
    "rent_paid",
    "landlord",
    "foreign_flag_note",
}
PURPOSE = "tax_landlord_pan"
PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
LOSS_HEADS = {"house_property", "capital_gains", "business"}


def current(person_id: uuid.UUID, fy: int) -> list[m.OwnerEntry]:
    """Latest version of each entry: those that no other row supersedes and that are not deleted."""
    rows = list(
        m.OwnerEntry.objects.filter(person_id=person_id, financial_year=fy).order_by(
            "created_at", "id"
        )
    )
    superseded = {r.supersedes_id for r in rows if r.supersedes_id}
    return [r for r in rows if r.id not in superseded and not r.deleted]


def to_json(row: m.OwnerEntry) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "kind": row.kind,
        "label": row.label,
        "amount": money(row.amount),
        "attrs": row.attrs,
        "landlord_pan_masked": f"XXXXXX{row.landlord_pan_last4}"
        if row.landlord_pan_last4
        else None,
        "status": "owner_entered",
    }


def list_entries(actor: Actor, person_id: uuid.UUID, fy: int) -> list[dict[str, Any]]:
    access.require_view(actor, person_id)
    return [to_json(r) for r in current(person_id, fy)]


def _amount(data: dict[str, Any]) -> Decimal | None:
    raw = data.get("amount")
    if raw is None:
        return None
    try:
        value = Decimal(str(raw["amount"] if isinstance(raw, dict) else raw))
    except (InvalidOperation, KeyError) as exc:
        raise errors.Invalid("The amount must be a number.") from exc
    if value < 0:
        raise errors.Invalid("Enter amounts as positive numbers; losses are entered as a loss.")
    return value


def add(
    actor: Actor, audit: AuditActor, person_id: uuid.UUID, data: dict[str, Any]
) -> m.OwnerEntry:
    access.require_view(actor, person_id)
    kind = data.get("kind")
    if kind not in KINDS:
        raise errors.Invalid("That kind of figure is not one the planner knows.")
    attrs = data.get("attrs") or {}
    if kind == "loss_carry_forward" and attrs.get("head") not in LOSS_HEADS:
        raise errors.Invalid("Say which head the loss belongs to.")
    if kind == "exemption_input" and not attrs.get("exemption_id"):
        raise errors.Invalid("Say which exemption the figure is for.")
    if kind == "gross_salary":
        documents.check_manual_form16(attrs, _amount(data))
    pan = (data.get("landlord_pan") or "").strip().upper() or None
    if pan and not PAN_RE.match(pan):
        raise errors.Invalid("A PAN has five letters, four digits and a letter.")
    supersedes = None
    if data.get("supersedes_id"):
        supersedes = m.OwnerEntry.objects.filter(
            id=data["supersedes_id"], person_id=person_id
        ).first()
        if supersedes is None:
            raise errors.NotFound("The figure you are changing does not exist.")
    row: m.OwnerEntry = m.OwnerEntry.objects.create(
        person_id=person_id,
        financial_year=data["financial_year"],
        kind=kind,
        label=data.get("label", ""),
        amount=_amount(data),
        attrs=attrs,
        landlord_pan_encrypted=fieldcrypt.seal(PURPOSE, pan) if pan else None,
        landlord_pan_last4=pan[-4:] if pan else None,
        supersedes=supersedes,
        deleted=bool(data.get("deleted", False)),
        created_by=str(audit.actor_id),
    )
    auditing.write(
        audit,
        "tax.owner_entry",
        "tax_owner_entry",
        row.id,
        None,
        {"id": str(row.id), "kind": kind, "financial_year": row.financial_year},
    )
    return row


def carry_forward_suggestion(person_id: uuid.UUID, fy: int) -> dict[str, Any] | None:
    """Last year's saved snapshot closing carry-forward, offered as a suggestion only (OQ-11)."""
    snap = (
        m.Snapshot.objects.filter(person_id=person_id, financial_year=fy - 1)
        .order_by("-created_at")
        .first()
    )
    if snap is None:
        return None
    carry = snap.result.get("carry_forward", {})
    if not carry:
        return None
    return {
        "financial_year": fy - 1,
        "snapshot_id": str(snap.id),
        "losses": [{"head": h, "amount": money(Decimal(a))} for h, a in carry.items()],
    }

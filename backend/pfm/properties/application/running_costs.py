# mypy: disable-error-code="no-any-return"
"""Running costs of a property: society maintenance, internet and the like (025).

A record of what the owner pays to keep the property, not a payment: nothing here posts to the
ledger. The reference (an internet account number, for example) is sealed; only its last four
characters are ever shown.
"""

from __future__ import annotations

import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.properties.application.audit import AuditActor, audit
from pfm.properties.application.errors import Invalid, NotFound
from pfm.properties.infrastructure import crypto
from pfm.properties.infrastructure import models as m

KINDS = {"society", "internet", "other"}
PAYERS = {"owner", "tenant", "unknown"}
MAX_AMOUNT = Decimal("1000000000000")


def get_running_cost(cost_id: uuid.UUID) -> m.RunningCost:
    try:
        return m.RunningCost.objects.get(id=cost_id)
    except m.RunningCost.DoesNotExist as exc:
        raise NotFound("That running cost does not exist.") from exc


def _apply(prop: m.ManagedProperty, row: m.RunningCost, data: dict[str, Any]) -> None:
    if "kind" in data:
        if data["kind"] not in KINDS:
            raise Invalid("Choose society, internet or other.")
        row.kind = str(data["kind"])
    if "provider" in data:
        provider = str(data["provider"] or "").strip()
        if len(provider) > 120:
            raise Invalid("The provider name is too long.")
        row.provider = provider
    if "payer" in data:
        if data["payer"] not in PAYERS:
            raise Invalid("Choose who pays: you, the tenant, or not known yet.")
        row.payer = str(data["payer"])
    if "monthly_amount" in data:
        raw = data["monthly_amount"]
        try:
            amount = None if raw in (None, "") else Decimal(str(raw))
            if amount is not None:
                if not amount.is_finite() or amount < 0 or amount >= MAX_AMOUNT:
                    raise ArithmeticError
                amount = amount.quantize(Decimal("0.0001"))
        except ArithmeticError as exc:
            raise Invalid(
                "The monthly amount must be a number, not negative or too large."
            ) from exc
        row.monthly_amount = amount
    if "note" in data:
        row.note = str(data["note"] or "").strip()
    if "active" in data:
        if not isinstance(data["active"], bool):
            raise Invalid("Active must be true or false.")
        row.active = data["active"]
    if "reference" in data:
        text = str(data["reference"] or "").strip()
        sealed = crypto.seal(prop.tenant_id, text) if text else None
        row.reference_ciphertext = sealed.ciphertext if sealed else None
        row.reference_last4 = sealed.last4 if sealed else None


@transaction.atomic
def add_running_cost(
    actor: AuditActor, prop: m.ManagedProperty, data: dict[str, Any]
) -> m.RunningCost:
    if data.get("kind") not in KINDS:
        raise Invalid("Choose society, internet or other.")
    unit_id = data.get("unit_id")
    if unit_id is not None and not m.Unit.objects.filter(id=unit_id, property=prop).exists():
        raise NotFound("That unit is not in this property.")
    row = m.RunningCost(property=prop, unit_id=unit_id, created_by=str(actor.actor_id))
    _apply(prop, row, data)
    row.save()
    audit(actor, "running_cost.add", "property_running_cost", row.id, None, {"kind": row.kind})
    return row


@transaction.atomic
def update_running_cost(
    actor: AuditActor, row: m.RunningCost, data: dict[str, Any]
) -> m.RunningCost:
    _apply(row.property, row, data)
    row.save()
    audit(
        actor, "running_cost.update", "property_running_cost", row.id, None,
        {"fields": sorted(data)},
    )  # fmt: skip
    return row

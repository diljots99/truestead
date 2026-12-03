"""Statement-stated values and owner estimates (FR-015, FR-030). Always labelled, always audited."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.investments.application.errors import InvalidTransaction
from pfm.investments.infrastructure.models import Holding, StatedValue

SOURCES = ("statement", "provider", "owner_estimate")


@transaction.atomic
def record(
    audit: AuditActor,
    holding: Holding,
    as_of: dt.date,
    amount: Decimal,
    source_kind: str,
    *,
    basis_note: str | None = None,
    document_id: uuid.UUID | None = None,
) -> StatedValue:
    if source_kind not in SOURCES:
        raise InvalidTransaction(f"A stated value comes from one of {', '.join(SOURCES)}.")
    if amount < 0:
        raise InvalidTransaction("A value cannot be negative.")
    if source_kind == "owner_estimate" and not (basis_note or "").strip():
        raise InvalidTransaction("Say what the estimate is based on.")
    row = StatedValue.objects.create(
        holding=holding,
        as_of=as_of,
        amount=amount,
        currency=holding.currency,
        source_kind=source_kind,
        document_id=document_id,
        basis_note=(basis_note or "").strip() or None,
        created_by=audit.actor_id,
    )
    record_audit(
        audit,
        "stated_value",
        "investment_holding",
        holding.id,
        after={
            "as_of": as_of.isoformat(),
            "amount": f"{amount:f}",
            "source": source_kind,
            "basis": row.basis_note,
        },
    )
    _announce(holding)
    return row  # type: ignore[no-any-return]


def _announce(holding: Holding) -> None:
    from pfm.common import events
    from pfm.investments.application.events import HoldingValuationInputsChanged

    events.publish(HoldingValuationInputsChanged(holding.tenant_id, holding.id))

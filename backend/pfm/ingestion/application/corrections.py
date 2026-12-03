"""Owner corrections to what was read (FR-013): audited, with a reason.

A correction never touches a posted entry.

A correction changes the staged value, records before and after, and runs the gate and duplicate
checks again. Posted entries are never edited: undo the import and read again instead.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal, InvalidOperation
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.ingestion.application import pipeline
from pfm.ingestion.application.errors import OwnerOnly
from pfm.ingestion.infrastructure.models import (
    ExtractedLine,
    ExtractedStatement,
    ExtractionCorrection,
    Import,
)

LINE_FIELDS = {"amount", "line_date", "direction", "description", "running_balance"}
STATEMENT_FIELDS = {
    "opening_balance",
    "closing_balance",
    "previous_balance",
    "total_amount_due",
    "period_start",
    "period_end",
}


def _parse(field: str, value: Any) -> Any:
    if value is None or value == "":
        if field in (
            "running_balance",
            "opening_balance",
            "closing_balance",
            "previous_balance",
            "total_amount_due",
        ):
            return None
        raise Problem(f"{field.replace('_', ' ')} cannot be empty.")
    try:
        if field in ("line_date", "period_start", "period_end"):
            return dt.date.fromisoformat(str(value))
        if field in (
            "amount",
            "running_balance",
            "opening_balance",
            "closing_balance",
            "previous_balance",
            "total_amount_due",
        ):
            parsed = Decimal(str(value))
            if field == "amount" and parsed < 0:
                raise Problem("An amount is positive; the direction says whether it is a debit.")
            return parsed
    except (ValueError, InvalidOperation) as exc:
        raise Problem(f"{field.replace('_', ' ')} is not a valid value.") from exc
    if field == "direction" and value not in ("debit", "credit"):
        raise Problem("Direction is debit or credit.")
    return str(value)


def _text(value: Any) -> str:
    return "" if value is None else (f"{value:f}" if isinstance(value, Decimal) else str(value))


@transaction.atomic
def correct(
    import_id: uuid.UUID,
    changes: dict[str, Any],
    reason: str,
    actor: Actor,
    audit: AuditActor,
    *,
    line_id: uuid.UUID | None = None,
    declared_by_owner: bool = False,
) -> Import:
    if not actor.is_owner:
        raise OwnerOnly("Ask the household owner to correct imports.")
    if not reason.strip():
        raise Problem("Say why you are correcting this.")
    imp: Import | None = Import.objects.select_for_update().filter(id=import_id).first()
    if imp is None:
        raise NotVisible("No such import.")
    if imp.state in ("posting", "posted", "undone"):
        raise Conflict("This import is posted. Undo it first to correct what was read.")
    st = ExtractedStatement.objects.get(import_obj=imp)
    target: Any
    allowed: set[str]
    if line_id is not None:
        target = ExtractedLine.objects.filter(id=line_id, import_obj=imp).first()
        if target is None:
            raise NotVisible("No such line.")
        allowed = LINE_FIELDS
    else:
        target, allowed = st, STATEMENT_FIELDS
    bad = set(changes) - allowed
    if bad or not changes:
        raise Problem("Only these can be corrected: " + ", ".join(sorted(allowed)) + ".")
    for field, raw in changes.items():
        after = _parse(field, raw)
        before = getattr(target, field)
        if before == after:
            continue
        ExtractionCorrection.objects.create(
            import_obj=imp,
            line_id=line_id,
            field=field,
            before=_text(before),
            after=_text(after),
            reason=reason.strip(),
            created_by=audit.actor_id,
        )
        setattr(target, field, after)
        record_audit(
            audit,
            "correct",
            "ingestion_import",
            imp.id,
            before={field: _text(before)},
            after={field: _text(after), "reason": reason.strip()},
        )
    if line_id is not None:
        target.corrected = True
    if declared_by_owner and line_id is None:
        st.balances_declared_by_owner = True
        target = st
    target.save()
    return pipeline.evaluate(imp, audit)

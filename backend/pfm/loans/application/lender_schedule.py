"""The lender's own schedule, attached beside the platform's projection (US5, research R9)."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor
from pfm.loans.application import core
from pfm.loans.infrastructure.models import LenderScheduleRow, Loan


@dataclass(frozen=True)
class LenderRow:
    due_date: dt.date
    emi: Decimal
    principal: Decimal | None = None
    interest: Decimal | None = None
    closing: Decimal | None = None


@transaction.atomic
def attach(
    actor: Actor,
    audit: AuditActor,
    loan: Loan,
    rows: list[LenderRow],
    document_id: uuid.UUID | None = None,
) -> int:
    """Store the rows of a newer lender schedule; the older rows are marked superseded."""
    core.require_owner(actor)
    if not rows or any(r.emi <= 0 for r in rows):
        raise Problem("Enter at least one row, each with an EMI above zero.")
    batch = uuid.uuid4()
    old = list(LenderScheduleRow.objects.filter(loan=loan, superseded_by_id__isnull=True))
    created = [
        LenderScheduleRow.objects.create(
            loan=loan,
            document_id=document_id,
            due_date=r.due_date,
            emi=r.emi,
            principal=r.principal,
            interest=r.interest,
            closing=r.closing,
            created_by=audit.actor_id,
        )
        for r in rows
    ]
    for row in old:  # append-only in spirit: only the pointer to the newer schedule is set
        LenderScheduleRow.objects.filter(id=row.id).update(superseded_by_id=created[0].id)
    record_audit(
        audit,
        "import",
        "loan_lender_schedule",
        batch,
        after={"loan_id": str(loan.id), "rows": len(rows)},
    )
    return len(rows)

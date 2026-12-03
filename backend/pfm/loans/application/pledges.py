"""Gold pledges and their history (US7, research R17)."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import Conflict, Problem
from pfm.identity.application.membership import Actor
from pfm.loans.application import core
from pfm.loans.application.errors import LoanNotAllowed
from pfm.loans.infrastructure.models import Loan, Pledge, PledgeHistory


@dataclass(frozen=True)
class ActivePledge:
    """The read DTO F06 treats as pledged gold: no loan number, no lender."""

    loan_id: uuid.UUID
    weight_grams: Decimal
    purity_karat: int | None
    purity_fineness: int | None
    state: str


@transaction.atomic
def add_pledge(
    actor: Actor,
    audit: AuditActor,
    loan: Loan,
    *,
    description: str,
    weight_grams: Decimal,
    pledged_on: dt.date,
    karat: int | None = None,
    fineness: int | None = None,
    pledge_ref: str | None = None,
    receipt_document_id: uuid.UUID | None = None,
) -> Pledge:
    core.require_owner(actor)
    if loan.kind != Loan.Kind.GOLD:
        raise LoanNotAllowed("Pledges belong to gold loans.")
    if weight_grams <= 0:
        raise Problem("The weight must be above zero.")
    if (karat is None) == (fineness is None):
        raise Problem("Give the purity as carat or as fineness, not both.")
    if karat is not None and not 8 <= karat <= 24:
        raise Problem("Carat runs from 8 to 24.")
    if fineness is not None and not 1 <= fineness <= 999:
        raise Problem("Fineness runs from 1 to 999 parts per thousand.")
    pledge = Pledge.objects.create(
        loan=loan,
        description=description.strip() or "Gold",
        weight_grams=weight_grams,
        purity_karat=karat,
        purity_fineness=fineness,
        pledge_ref=pledge_ref,
        receipt_document_id=receipt_document_id,
        pledged_on=pledged_on,
        created_by=audit.actor_id,
    )
    PledgeHistory.objects.create(
        pledge=pledge, loan=loan, from_date=pledged_on, created_by=audit.actor_id
    )
    record_audit(
        audit,
        "create",
        "loan_pledge",
        pledge.id,
        after={"loan_id": str(loan.id), "weight": str(weight_grams)},
    )
    return pledge  # type: ignore[no-any-return]


@transaction.atomic
def release(actor: Actor, audit: AuditActor, loan: Loan, pledge: Pledge, on: dt.date) -> Pledge:
    core.require_owner(actor)
    if pledge.loan_id != loan.id:
        raise Problem("That pledge belongs to another loan.")
    if pledge.state == "released":
        raise Conflict("This pledge was already released.")
    pledge.state = "released"
    pledge.released_on = on
    pledge.save()
    PledgeHistory.objects.create(
        pledge=pledge, loan=loan, from_date=on, to_date=on, created_by=audit.actor_id
    )
    record_audit(audit, "release", "loan_pledge", pledge.id, after={"released_on": on.isoformat()})
    return pledge


@transaction.atomic
def renew_to(actor: Actor, audit: AuditActor, old: Loan, new: Loan, on: dt.date) -> int:
    """Keep the pledges when a gold loan is renewed: they move to the new loan, with history."""
    core.require_owner(actor)
    moved = 0
    for pledge in Pledge.objects.filter(loan=old, state="active"):
        pledge.loan = new
        pledge.save()
        PledgeHistory.objects.create(
            pledge=pledge, loan=new, from_date=on, created_by=audit.actor_id
        )
        moved += 1
    return moved


def active_for(loan: Loan) -> list[Pledge]:
    return list(Pledge.objects.filter(loan=loan, state="active").order_by("pledged_on"))


def list_active() -> list[ActivePledge]:
    return [
        ActivePledge(p.loan_id, Decimal(p.weight_grams), p.purity_karat, p.purity_fineness, p.state)
        for p in Pledge.objects.filter(state="active")
    ]

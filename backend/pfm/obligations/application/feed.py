"""ObligationFeed: how loans and cards own their obligations (FR-007, T027, T075).

An owner module creates the obligation here and pushes each occurrence's status. Status then
comes only from the owner: this module never matches payments to such an obligation, and a
manual match is refused with `owned_by_other_feature`.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from django.db import transaction

from pfm.audit.application.services import SYSTEM
from pfm.common.clock import household_today
from pfm.common.problems import Conflict, Problem
from pfm.identity.application.membership import owner_actor
from pfm.obligations.application import generation, obligations, reminders
from pfm.obligations.application.dto import ObligationData, TermsData
from pfm.obligations.infrastructure.models import Obligation, Occurrence

OWNER_MODULES = ("loans", "cards")


class OwnedByOtherFeature(Conflict):
    code = "owned_by_other_feature"
    title = "This is tracked by another feature"


def _owner() -> object:
    actor = owner_actor()
    if actor is None:  # pragma: no cover - a household always has an owner
        raise Problem("The household has no owner.", code="no_owner")
    return actor


@transaction.atomic
def register(
    owner_module: str,
    source_ref: uuid.UUID,
    kind: str,
    payee_label: str,
    terms: TermsData,
    linked_type: str | None = None,
    linked_id: uuid.UUID | None = None,
) -> Obligation:
    """Create (or return) the obligation an owner module owns. Idempotent on `source_ref`."""
    if owner_module not in OWNER_MODULES:
        raise Problem("Unknown owner module.", code="invalid_owner_module")
    existing = Obligation.objects.filter(owner_module=owner_module, source_ref=source_ref).first()
    if existing is not None:
        return existing  # type: ignore[no-any-return]
    source = "loan_emi" if owner_module == "loans" else "card_bill"
    data = ObligationData(
        kind=kind,
        payee_label=payee_label,
        terms=terms,
        source=source,
        source_ref=source_ref,
        owner_module=owner_module,
        linked_type=linked_type,
        linked_id=linked_id,
        confirm_duplicate=True,
    )
    return obligations.create(_owner(), SYSTEM, data)  # type: ignore[arg-type]


@transaction.atomic
def push_status(
    owner_module: str,
    source_ref: uuid.UUID,
    due_date: dt.date,
    amount: Decimal | None,
    paid_amount: Decimal,
) -> Occurrence:
    """The owner module reports an occurrence: its amount (when known) and what is paid so far."""
    ob = Obligation.objects.get(owner_module=owner_module, source_ref=source_ref)
    occ = ob.occurrences.filter(due_date=due_date).first()
    if occ is None:
        terms = ob.terms.order_by("-effective_from").first()
        occ = Occurrence.objects.create(obligation=ob, due_date=due_date, terms=terms)
        generation.log(occ, "generated", {"by": owner_module})
    if amount is not None:
        occ.amount, occ.amount_basis, occ.state = amount, "received", "received"
    occ.owner_paid_amount = paid_amount
    occ.save()
    generation.log(occ, "amount_received", {"by": owner_module})
    if amount is not None and paid_amount >= amount > 0:
        reminders.cancel_occurrence(occ, "paid")
    return occ  # type: ignore[no-any-return]


def refuse_if_owned(occ: Occurrence) -> None:
    if occ.obligation.owner_module:
        raise OwnedByOtherFeature(
            "This payment is tracked by the loan or card feature, so it cannot be matched here."
        )


def today() -> dt.date:
    return household_today()

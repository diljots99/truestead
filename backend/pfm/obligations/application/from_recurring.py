"""An F01 recurring item becomes an obligation that mirrors it without copying it (T028).

The obligation carries `source_ref` = the recurring item. Its schedule is read through the ledger
application interface and mapped onto this module's schedule kinds; the item stays the single
source of its definition.
"""

from __future__ import annotations

import uuid

from pfm.audit.application.services import AuditActor
from pfm.common.problems import Problem
from pfm.identity.application.membership import Actor
from pfm.ledger.application import recurring
from pfm.obligations.application import obligations
from pfm.obligations.application.dto import ObligationData, TermsData
from pfm.obligations.infrastructure.models import Obligation

FREQUENCY = {
    "weekly": "weekly",
    "monthly": "monthly",
    "quarterly": "quarterly",
    "yearly": "yearly",
    "every_n_months": "every_n_months",
}


def link(
    actor: Actor,
    audit: AuditActor,
    item_id: uuid.UUID,
    kind: str = "bill",
    responsible_person_id: uuid.UUID | None = None,
) -> Obligation:
    existing = Obligation.objects.filter(source="ledger_recurring", source_ref=item_id).first()
    if existing is not None:
        return existing  # type: ignore[no-any-return]
    item = recurring.get_item(actor, item_id)
    if item.kind != "expense":
        raise Problem("Only a repeating expense can become an obligation.", code="not_an_expense")
    if item.frequency not in FREQUENCY:
        raise Problem(
            "Daily-interval items cannot be tracked as obligations.", code="unsupported_schedule"
        )
    terms = TermsData(
        effective_from=item.start_date,
        schedule_kind=FREQUENCY[item.frequency],
        anchor_date=item.start_date,
        responsible_person_id=responsible_person_id or actor.person_id,
        amount=item.amount,
        currency=item.currency,
        interval_n=item.interval_n,
    )
    data = ObligationData(
        kind=kind,
        payee_label=item.name,
        terms=terms,
        source="ledger_recurring",
        source_ref=item.id,
        confirm_duplicate=True,
    )
    return obligations.create(actor, audit, data)

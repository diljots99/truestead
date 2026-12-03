"""The owner's data export for obligations (T149, Principle X).

Identifiers are exported masked: consumer and mandate numbers never leave in the clear.
"""

from __future__ import annotations

from typing import Any

from pfm.obligations.application import bills, mandates, read_model
from pfm.obligations.infrastructure.models import (
    AdvanceCoverage,
    Bill,
    Mandate,
    Obligation,
    ObligationMatch,
    Occurrence,
    PaymentCredit,
    Subscription,
)


def export_data() -> dict[str, Any]:
    return {
        "obligations": [
            {
                "id": str(o.id),
                "kind": o.kind,
                "payee_label": o.payee_label,
                "state": o.state,
                "source": o.source,
                "property_label": o.property_label,
            }
            for o in Obligation.objects.order_by("created_at")
        ],
        "occurrences": [
            {
                "id": str(o.id),
                "obligation_id": str(o.obligation_id),
                "due_date": o.due_date,
                "amount": read_model.money_json(o.amount),
                "state": o.state,
            }
            for o in Occurrence.objects.order_by("due_date")
        ],
        "bills": [bills.bill_json(b) for b in Bill.objects.select_related("occurrence")],
        "matches": [
            {
                "id": str(m.id),
                "occurrence_id": str(m.occurrence_id),
                "entry_id": str(m.entry_id),
                "amount": read_model.money_json(m.amount),
                "how": m.how,
                "state": m.state,
            }
            for m in ObligationMatch.objects.order_by("created_at")
        ],
        "coverages": [str(c.id) for c in AdvanceCoverage.objects.all()],
        "credits": [str(c.id) for c in PaymentCredit.objects.all()],
        "mandates": [mandates.mandate_json(m) for m in Mandate.objects.all()],
        "subscriptions": [
            {"id": str(s.id), "provider": s.provider, "status": s.status}
            for s in Subscription.objects.all()
        ],
    }

"""One occurrence with its bill, matches, proposals, coverage, documents and reminders."""

from __future__ import annotations

from typing import Any

from pfm.common.clock import household_today
from pfm.documents.application import links
from pfm.notifications.application import publish
from pfm.obligations.application import bills, coverage, match_actions, read_model
from pfm.obligations.application.link_targets import KIND
from pfm.obligations.infrastructure.models import AdvanceCoverageItem, Occurrence


def occurrence_detail(occ: Occurrence) -> dict[str, Any]:
    out = read_model.summaries([occ], household_today())[0]
    bill = getattr(occ, "bill", None) if hasattr(occ, "bill") else None
    item = (
        AdvanceCoverageItem.objects.filter(occurrence=occ, active=True)
        .select_related("coverage__match")
        .first()
    )
    out.update(
        {
            "bill": bills.bill_json(bill, occ.terms.currency) if bill else None,
            "matches": [match_actions.match_json(m) for m in occ.matches.order_by("created_at")],
            "proposals": [
                match_actions.proposal_json(p) for p in occ.proposals.filter(state="open")
            ],
            "coverage": coverage.coverage_json(item.coverage) if item else None,
            "documents": [d["document_id"] for d in links.for_target(KIND, occ.id)],
            "reminders": [
                {"due_at": when.isoformat(), "state": state}
                for when, state in publish.scheduled_by_prefix(f"reminder:{occ.id}:")
            ],
        }
    )
    return out

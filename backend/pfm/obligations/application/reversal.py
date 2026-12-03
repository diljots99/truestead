"""Reversal handler: reversing a payment entry voids its matches (FR-008, T073)."""

from __future__ import annotations

import uuid

from pfm.audit.application.services import SYSTEM
from pfm.ledger.application import obligation_port as ledger
from pfm.obligations.application import matching
from pfm.obligations.infrastructure.models import MatchProposal, ObligationMatch


def void_for_entry(entry_id: uuid.UUID, cause: str = "ledger_reversal") -> int:
    """Void every active match on an entry and close its proposals. Rows are kept."""
    count = 0
    for match in ObligationMatch.objects.filter(entry_id=entry_id, state="active").select_related(
        "occurrence"
    ):
        matching.void_match(match, cause, SYSTEM)
        count += 1
    MatchProposal.objects.filter(entry_id=entry_id, state="open").update(state="expired")
    return count


def handle(reversal_entry_id: uuid.UUID) -> int:
    original = ledger.reversed_entry_id(reversal_entry_id)
    return void_for_entry(original) if original is not None else 0

"""Renewal obligations from document expiry dates in the vault (FR-002, T057)."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from pfm.audit.application.services import SYSTEM
from pfm.common.clock import household_today
from pfm.documents.application import expiry
from pfm.identity.application.membership import Actor, owner_actor
from pfm.obligations.application import obligations
from pfm.obligations.application.dto import ObligationData, TermsData
from pfm.obligations.infrastructure.models import Obligation

LOOKAHEAD_DAYS = 90


def _label(doc: dict[str, Any]) -> str:
    return str(doc.get("issuer_name") or doc.get("original_filename") or "Document renewal")


def sync(actor: Actor | None = None, today: dt.date | None = None) -> int:
    """Create a one-off obligation for each upcoming document renewal not yet tracked."""
    owner = actor or owner_actor()
    if owner is None:
        return 0
    day = today or household_today()
    made = 0
    for doc in expiry.upcoming(day + dt.timedelta(days=LOOKAHEAD_DAYS), owner):
        due = doc.get("renew_by") or doc.get("expires_on")
        if due is None:
            continue
        ref = uuid.UUID(str(doc["id"]))
        if Obligation.objects.filter(source="document_expiry", source_ref=ref).exists():
            continue
        terms = TermsData(
            effective_from=due,
            schedule_kind="one_off",
            anchor_date=due,
            responsible_person_id=owner.person_id,
        )
        obligations.create(
            owner,
            SYSTEM,
            ObligationData(
                "fee",
                _label(doc),
                terms,
                source="document_expiry",
                source_ref=ref,
                linked_type="document",
                linked_id=ref,
                confirm_duplicate=True,
            ),
        )
        made += 1
    return made

"""Who sees which obligation (FR-031). One function, used by every read and write.

The owner sees everything. A member sees obligations they are responsible for and obligations
paid from an account they can see. Anything else is "not found", never "forbidden", so its
existence is not revealed.
"""

from __future__ import annotations

import uuid
from typing import Any

from pfm.accounts.application import obligation_port
from pfm.common.problems import NotVisible
from pfm.identity.application.membership import Actor
from pfm.obligations.infrastructure.models import Obligation, ObligationTerms


def latest_terms(obligation_id: uuid.UUID) -> ObligationTerms:
    row: ObligationTerms | None = (
        ObligationTerms.objects.filter(obligation_id=obligation_id)
        .order_by("-effective_from")
        .first()
    )
    assert row is not None, "an obligation always has at least one terms version"
    return row


def visible_obligations(actor: Actor) -> Any:
    """A queryset of the obligations the actor may see."""
    qs = Obligation.objects.all()
    if actor.is_owner:
        return qs
    accounts = obligation_port.visible_ids(actor)
    allowed = set()
    for ob_id, resp, acct in (
        ObligationTerms.objects.order_by("obligation_id", "-effective_from")
        .distinct("obligation_id")
        .values_list("obligation_id", "responsible_person_id", "paying_account_id")
    ):
        if resp == actor.person_id or (acct is not None and acct in accounts):
            allowed.add(ob_id)
    return qs.filter(id__in=allowed)


def get_obligation(actor: Actor, obligation_id: uuid.UUID) -> Obligation:
    row = visible_obligations(actor).filter(id=obligation_id).first()
    if row is None:
        raise NotVisible("No such obligation.")
    found: Obligation = row
    return found


def can_see(actor: Actor, obligation_id: uuid.UUID) -> bool:
    return visible_obligations(actor).filter(id=obligation_id).exists()  # type: ignore[no-any-return]

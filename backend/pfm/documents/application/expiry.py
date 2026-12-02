"""Expiry and renewal dates for reminders (FR-013). The vault sends no reminders itself."""

from __future__ import annotations

import datetime as dt
from typing import Any

from django.db.models import Q

from pfm.documents.application import access, readmodel
from pfm.documents.infrastructure.models import DocumentDetail
from pfm.identity.application.membership import Actor


def upcoming(until: dt.date, actor: Actor | None = None) -> list[dict[str, Any]]:
    """Active documents with an expiry or renewal date up to `until`, soonest first.

    Called by the reminders feature (F10) with an owner actor; bin and quarantined documents
    never appear.
    """
    qs = DocumentDetail.objects.select_related("document").filter(
        Q(expires_on__lte=until) | Q(renew_by__lte=until)
    )
    if actor is not None:
        qs = qs.filter(document__in=access.visible_documents(actor))
    else:
        qs = qs.filter(document__lifecycle="active")
    rows = sorted(qs, key=lambda r: min(d for d in (r.renew_by, r.expires_on) if d is not None))
    return [readmodel.summary(r.document, r) for r in rows]

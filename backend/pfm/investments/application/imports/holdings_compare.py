"""Compare the quantity a holdings statement shows with the replayed position (FR-007)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from pfm.audit.application.services import AuditActor
from pfm.investments.infrastructure.models import Holding


def compare_sections(
    audit: AuditActor,
    by_ref: dict[str, Holding],
    sections: list[dict[str, Any]],
    discrepancies: Any,
) -> int:
    opened = 0
    for section in sections:
        holding = by_ref.get(str(section.get("key", "")))
        as_of = section.get("as_of")
        if holding is None or as_of is None or section.get("closing") is None:
            continue
        found = discrepancies.open_if_different(
            audit,
            holding,
            dt.date.fromisoformat(str(as_of)),
            Decimal(str(section["closing"])),
            int(section.get("decimals", 3)),
        )
        opened += found is not None
    return opened

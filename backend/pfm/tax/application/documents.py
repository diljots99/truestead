"""Manual entry of document figures when no reader applies (FR-015a). Labelled owner-entered and
validated by the same tie-out rule as a reader's output."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from pfm.tax.application import errors
from pfm.tax.domain import documents as docs


def check_manual_form16(attrs: dict[str, Any], gross: Decimal | None) -> docs.Form16 | None:
    """Validate figures an owner typed from a Form 16. No quarters given: nothing to tie out."""
    quarters = attrs.get("tds_by_quarter")
    if quarters is None:
        return None
    try:
        parts = tuple(Decimal(str(q)) for q in quarters)
        total = Decimal(str(attrs["total_tds"]))
    except (InvalidOperation, KeyError, TypeError) as exc:
        raise errors.Invalid("Give the tax deducted in each quarter and the stated total.") from exc
    doc = docs.Form16(attrs.get("employer", "Employer"), 0, gross or Decimal(0), {}, parts, total)
    problems = docs.tie_out(doc)
    if problems:
        raise errors.TieOutFailed(" ".join(problems), problems=problems)
    return doc

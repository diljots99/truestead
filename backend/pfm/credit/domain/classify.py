"""Account classification from the reference maps: platform kind, revolving, status class."""

from __future__ import annotations

from dataclasses import dataclass

from pfm.credit.domain import reference
from pfm.credit.domain.schema import ReadAccount


@dataclass(frozen=True)
class Classification:
    platform_kind: str | None
    revolving: bool
    status_class: str
    adverse_label: str | None


def classify(account: ReadAccount) -> Classification:
    row = reference.type_map().get(account.bureau_account_type.strip().lower())
    kind = row["platform_kind"] if row else None
    revolving = bool(row and row["revolving"])
    status = reference.status_map().get((account.bureau_status or "").strip().lower())
    status_class = status["class"] if status else "unknown"
    label = status["label"] if status else None
    if account.close_date is not None and status_class in ("normal", "unknown"):
        status_class = "closed"
    return Classification(kind, revolving, status_class, label)


def month_class(days_past_due: int | None, status_code: str | None) -> str:
    """on_time, late, adverse or no_data for one payment-history month."""
    code = (status_code or "").strip().lower()
    mapped = reference.status_map().get(code)
    if mapped is not None and mapped["class"] == "adverse":
        return "adverse"
    if days_past_due is None:
        return "no_data"
    return "late" if days_past_due > 0 else "on_time"

"""Alert emails: fingerprints and reconciliation with the statement that follows (FR-029).

An alert becomes an Inferred entry. When the statement arrives, a matching line confirms it; a
statement that covers the alert's date with no matching line raises a discrepancy.
"""

from __future__ import annotations

import datetime as dt
import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from pfm.ingestion.domain.matching import Candidate, MatchLine, assign


def fingerprint(
    account_last4: str | None,
    day: dt.date | None,
    amount: Decimal,
    direction: str,
    reference: str | None,
) -> str:
    base = "|".join(
        [
            account_last4 or "",
            day.isoformat() if day else "",
            f"{amount:f}",
            direction,
            (reference or "").strip().lower(),
        ]
    )
    return hashlib.sha256(base.encode()).hexdigest()


@dataclass(frozen=True)
class OpenAlert:
    entry_id: str
    date: dt.date
    amount: Decimal
    direction: str
    reference: str | None = None


@dataclass(frozen=True)
class Reconciliation:
    confirmed: dict[str, int]  # entry_id -> statement line key
    discrepancies: tuple[str, ...]  # entry ids covered by the statement but not on it


def reconcile(
    alerts: Sequence[OpenAlert],
    lines: Sequence[MatchLine],
    period_start: dt.date,
    period_end: dt.date,
) -> Reconciliation:
    cands = [
        Candidate(a.entry_id, a.date, a.amount, a.direction, "alert", a.reference) for a in alerts
    ]
    assigned, _ambiguous = assign(lines, cands)
    confirmed = {a.entry_id: a.key for a in assigned}
    discrepancies = tuple(
        a.entry_id
        for a in alerts
        if a.entry_id not in confirmed and period_start <= a.date <= period_end
    )
    return Reconciliation(confirmed, discrepancies)

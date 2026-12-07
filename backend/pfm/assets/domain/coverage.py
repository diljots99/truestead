"""Coverage status and the plain-words chain, computed on read (R9)."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable
from dataclasses import dataclass

LABELS = {
    "manufacturer_warranty": "Manufacturer warranty",
    "extended_warranty": "Extended warranty",
    "amc": "AMC",
}


@dataclass(frozen=True)
class CoverRow:
    kind: str
    provider: str
    start_date: dt.date
    end_date: dt.date | None
    state: str = "active"


@dataclass(frozen=True)
class Coverage:
    status: str  # covered | expiring | expired | unknown | none
    chain: str
    next_end: dt.date | None


def coverage(covers: Iterable[CoverRow], on: dt.date, expiring_days: int = 60) -> Coverage:
    rows = sorted((c for c in covers if c.state == "active"), key=lambda c: c.start_date)
    if not rows:
        return Coverage("none", "No warranty or AMC recorded.", None)
    chain = ", then ".join(
        f"{LABELS.get(c.kind, c.kind)} "
        + (f"to {c.end_date:%d %b %Y}" if c.end_date else "(end date unknown)")
        for c in rows
    )
    running = [c for c in rows if c.end_date is None or c.end_date >= on]
    live = [c for c in running if c.start_date <= on]
    if any(c.end_date is None for c in live):
        return Coverage("unknown", chain, None)
    if live:
        end = max(c.end_date for c in live if c.end_date)
        # a cover that starts when this one ends keeps the asset covered
        while True:
            nxt = [
                c
                for c in rows
                if c.end_date and c.start_date <= end + dt.timedelta(days=1) and c.end_date > end
            ]
            if not nxt:
                break
            end = max(c.end_date for c in nxt if c.end_date)
        status = "expiring" if (end - on).days <= expiring_days else "covered"
        return Coverage(status, chain, end)
    if any(c.end_date is None for c in rows if c.start_date > on):
        return Coverage("unknown", chain, None)
    upcoming = [c for c in rows if c.start_date > on and c.end_date]
    if upcoming:
        return Coverage("covered", chain, max(c.end_date for c in upcoming if c.end_date))
    if any(c.end_date is None for c in rows):
        return Coverage("unknown", chain, None)
    return Coverage("expired", chain, None)

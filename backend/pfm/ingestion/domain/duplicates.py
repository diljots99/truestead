"""Duplicate detection: signatures, occurrence indexes, overlap trimming (FR-014 to FR-018, R11).

Identical same-day lines are told apart by an occurrence index, so two real payments of the same
amount are never merged. Overlapping periods post the union exactly once.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal


def normalise(narration: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", narration.lower()).strip()


@dataclass(frozen=True)
class SigLine:
    date: dt.date | None
    amount: Decimal
    direction: str
    narration: str
    balance: Decimal | None = None


def _base(line: SigLine) -> str:
    return "|".join(
        [
            line.date.isoformat() if line.date else "",
            f"{line.amount:f}",
            line.direction,
            normalise(line.narration),
            f"{line.balance:f}" if line.balance is not None else "",
        ]
    )


def line_signatures(lines: Sequence[SigLine]) -> list[str]:
    """One signature per line; equal lines get occurrence indexes 1, 2, ... in order."""
    seen: Counter[str] = Counter()
    out = []
    for line in lines:
        base = _base(line)
        seen[base] += 1
        out.append(hashlib.sha256(f"{base}|{seen[base]}".encode()).hexdigest())
    return out


def content_signature(signatures: Iterable[str]) -> str:
    return hashlib.sha256("\n".join(signatures).encode()).hexdigest()


@dataclass(frozen=True)
class Trim:
    start: dt.date | None
    end: dt.date | None
    empty: bool = False  # the whole period is already covered
    mismatch: bool = False  # covered strictly in the middle: cannot trim to one range


def trim_period(start: dt.date, end: dt.date, covered: Sequence[tuple[dt.date, dt.date]]) -> Trim:
    """The part of [start, end] not already covered by posted statements."""
    new_start, new_end = start, end
    for c_start, c_end in sorted(covered):
        if c_end < new_start or c_start > new_end:
            continue
        if c_start <= new_start and c_end >= new_end:
            return Trim(None, None, empty=True)
        if c_start <= new_start:
            new_start = c_end + dt.timedelta(days=1)
        elif c_end >= new_end:
            new_end = c_start - dt.timedelta(days=1)
        else:
            return Trim(None, None, mismatch=True)
    return Trim(new_start, new_end)


def classify(
    signatures: Sequence[str],
    dates: Sequence[dt.date | None],
    known: set[str],
    trim: Trim,
) -> list[str]:
    """dup_status per line: already_imported, outside_period, or new."""
    out = []
    for sig, day in zip(signatures, dates, strict=True):
        if sig in known:
            out.append("already_imported")
        elif (
            trim.start is not None
            and trim.end is not None
            and day is not None
            and not (trim.start <= day <= trim.end)
        ):
            out.append("outside_period")
        else:
            out.append("new")
    return out

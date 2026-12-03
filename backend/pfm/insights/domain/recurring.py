"""Recurring payment detection as a pure function (research R18)."""

from __future__ import annotations

import calendar
import datetime as dt
import hashlib
import itertools
import uuid
from dataclasses import dataclass
from decimal import Decimal
from statistics import median

BANDS = {  # name: (low gap, high gap, nominal days)
    "weekly": (6, 8, 7),
    "monthly": (27, 33, 30),
    "quarterly": (84, 98, 91),
    "yearly": (350, 380, 365),
}
MIN_OCCURRENCES = 3
FIXED_TOLERANCE = Decimal("0.05")
VARIABLE_TOLERANCE = Decimal("0.35")


@dataclass(frozen=True)
class Occurrence:
    entry_id: uuid.UUID
    date: dt.date
    amount: Decimal


@dataclass(frozen=True)
class Detected:
    frequency: str
    amount_class: str
    amount: Decimal
    next_expected: dt.date
    evidence: list[Occurrence]
    signature: str


def _in_band(gap: int, band: tuple[int, int, int]) -> bool:
    return band[0] <= gap <= band[1]


def classify_frequency(dates: list[dt.date]) -> str | None:
    """The frequency whose band fits the gaps, tolerating exactly one missed occurrence."""
    gaps = [(b - a).days for a, b in itertools.pairwise(dates)]
    if len(gaps) < MIN_OCCURRENCES - 1:
        return None
    for name, band in BANDS.items():
        ok = [g for g in gaps if _in_band(g, band)]
        doubled = [g for g in gaps if _in_band(g, (band[0] * 2, band[1] * 2, band[2] * 2))]
        if len(ok) + len(doubled) == len(gaps) and len(doubled) <= 1 and len(ok) >= 1:
            return name
    return None


def amount_class(amounts: list[Decimal]) -> tuple[str, Decimal] | None:
    mid = Decimal(str(median(amounts)))
    if mid <= 0:
        return None
    spread = max(abs(a - mid) for a in amounts) / mid
    if spread <= FIXED_TOLERANCE:
        return "fixed", mid
    if spread <= VARIABLE_TOLERANCE:
        return "variable", mid
    return None


def next_date(frequency: str, last: dt.date) -> dt.date:
    if frequency == "weekly":
        return last + dt.timedelta(days=7)
    months = {"monthly": 1, "quarterly": 3, "yearly": 12}[frequency]
    index = last.year * 12 + last.month - 1 + months
    year, month = divmod(index, 12)
    return dt.date(year, month + 1, min(last.day, calendar.monthrange(year, month + 1)[1]))


def signature(payee_id: uuid.UUID, frequency: str, amount_cls: str) -> str:
    return hashlib.sha256(f"{payee_id}|{frequency}|{amount_cls}".encode()).hexdigest()[:32]


def detect(payee_id: uuid.UUID, occurrences: list[Occurrence]) -> Detected | None:
    ordered = sorted(occurrences, key=lambda o: o.date)
    if len(ordered) < MIN_OCCURRENCES:
        return None
    freq = classify_frequency([o.date for o in ordered])
    if freq is None:
        return None
    cls = amount_class([o.amount for o in ordered])
    if cls is None:
        return None
    return Detected(
        freq,
        cls[0],
        cls[1],
        next_date(freq, ordered[-1].date),
        ordered,
        signature(payee_id, freq, cls[0]),
    )

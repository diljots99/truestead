"""The four unusual-spending detectors as pure functions (research R19)."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

HISTORY_DAYS = 90
RECENCY_DAYS = 35


@dataclass(frozen=True)
class Spend:
    entry_id: uuid.UUID
    date: dt.date
    amount: Decimal
    payee_id: uuid.UUID | None
    account_id: uuid.UUID | None
    at: dt.datetime | None = None


@dataclass(frozen=True)
class Finding:
    type: str
    pattern_key: str
    amount: Decimal
    entry_ids: tuple[uuid.UUID, ...]
    explanation: dict[str, str] = field(default_factory=dict)


def new_payee(
    spend: Spend, earlier: list[Spend], first_seen: dt.date | None, threshold: Decimal
) -> Finding | None:
    """A payee never seen before, paid at least `threshold`, with 90 days of ledger history."""
    if spend.payee_id is None or spend.amount < threshold:
        return None
    if first_seen is None or (spend.date - first_seen).days < HISTORY_DAYS:
        return None
    if any(e.payee_id == spend.payee_id for e in earlier):
        return None
    return Finding(
        "new_payee",
        f"new_payee:{spend.payee_id}",
        spend.amount,
        (spend.entry_id,),
        {
            "rule": f"First payment to this payee, and at least {threshold} (your threshold).",
            "amount": str(spend.amount),
        },
    )


def duplicate(spend: Spend, earlier: list[Spend], window_hours: int) -> Finding | None:
    """Same payee, amount and account within the window (default 24 hours)."""
    if spend.payee_id is None:
        return None
    for other in earlier:
        if (
            other.entry_id != spend.entry_id
            and other.payee_id == spend.payee_id
            and other.amount == spend.amount
            and other.account_id == spend.account_id
            and _hours_apart(other, spend) <= window_hours
        ):
            pair = tuple(sorted((other.entry_id, spend.entry_id), key=str))
            return Finding(
                "duplicate",
                f"duplicate:{pair[0]}:{pair[1]}",
                spend.amount,
                pair,
                {
                    "rule": f"Same payee, amount and account within {window_hours} hours.",
                    "amount": str(spend.amount),
                },
            )
    return None


def _hours_apart(a: Spend, b: Spend) -> float:
    if a.at is not None and b.at is not None:
        return abs((a.at - b.at).total_seconds()) / 3600
    return abs((a.date - b.date).days) * 24


def category_spike(
    category_id: uuid.UUID,
    month: str,
    month_to_date: Decimal,
    previous: list[Decimal],
    band_percent: int,
    floor: Decimal,
    min_history: int,
) -> Finding | None:
    """Month-to-date above the recent average by the band and by at least the floor."""
    if len(previous) < min_history:
        return None
    average = sum(previous, Decimal(0)) / len(previous)
    limit = average * (100 + band_percent) / 100
    if month_to_date > limit and month_to_date - average >= floor:
        return Finding(
            "category_spike",
            f"category_spike:{category_id}:{month}",
            month_to_date,
            (),
            {
                "rule": (
                    f"More than {band_percent}% above the {len(previous)}-month average "
                    f"and at least {floor} more."
                ),
                "average": f"{average:.2f}",
                "this_month": str(month_to_date),
            },
        )
    return None


def fee_spike(
    month: str, month_fees: Decimal, previous: list[Decimal], band_percent: int, min_history: int
) -> Finding | None:
    if len(previous) < min_history:
        return None
    average = sum(previous, Decimal(0)) / len(previous)
    if average > 0 and month_fees > average * (100 + band_percent) / 100:
        return Finding(
            "fee_spike",
            f"fee_spike:{month}",
            month_fees,
            (),
            {
                "rule": (
                    f"Bank charges more than {band_percent}% above the "
                    f"{len(previous)}-month average."
                ),
                "average": f"{average:.2f}",
                "this_month": str(month_fees),
            },
        )
    return None

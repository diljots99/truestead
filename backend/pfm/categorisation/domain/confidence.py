"""Confidence levels and their fixed numeric mapping (research R4)."""

from __future__ import annotations

from decimal import Decimal

HIGH = "high"
MEDIUM = "medium"
LOW = "low"
NUMERIC = {HIGH: Decimal("0.9500"), MEDIUM: Decimal("0.7000"), LOW: Decimal("0.4000")}


def numeric(level: str) -> Decimal:
    return NUMERIC[level]


def level_of(value: Decimal) -> str:
    if value >= NUMERIC[HIGH]:
        return HIGH
    return MEDIUM if value >= NUMERIC[MEDIUM] else LOW


def cap_at_medium(level: str) -> str:
    return MEDIUM if level == HIGH else level

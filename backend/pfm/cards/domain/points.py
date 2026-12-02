"""Reward points chain (FR-023). Points are never money."""

from __future__ import annotations

import datetime as dt


def chain_ok(
    opening: int | None,
    earned: int | None,
    redeemed: int | None,
    expired: int | None,
    closing: int | None,
) -> bool:
    """opening + earned - redeemed - expired = closing. Missing parts count as zero; a missing
    opening or closing cannot be checked and is not a break."""
    if opening is None or closing is None:
        return True
    return opening + (earned or 0) - (redeemed or 0) - (expired or 0) == closing


def continues(previous_closing: int | None, opening: int | None) -> bool | None:
    """Does this statement open where the last one closed? None when either is unknown."""
    if previous_closing is None or opening is None:
        return None
    return previous_closing == opening


def expiring_soon(expiring_on: dt.date | None, today: dt.date, days: int = 60) -> bool:
    return expiring_on is not None and today <= expiring_on <= today + dt.timedelta(days=days)

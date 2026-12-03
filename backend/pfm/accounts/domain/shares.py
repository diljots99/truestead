"""Holder and responsibility shares: the implementation moved to `pfm.common.shares` (F06 R10).

This module keeps F02's import path working and adds nothing.
"""

from pfm.common.shares import (
    BASES,
    HUNDRED,
    Allocation,
    Share,
    ShareError,
    SharesNot100,
    ShareVersion,
    allocate_balance,
    held_by_others,
    my_pct,
    shares_on,
    validate_shares,
    with_default_responsibility,
)

__all__ = [
    "BASES",
    "HUNDRED",
    "Allocation",
    "Share",
    "ShareError",
    "ShareVersion",
    "SharesNot100",
    "allocate_balance",
    "held_by_others",
    "my_pct",
    "shares_on",
    "validate_shares",
    "with_default_responsibility",
]

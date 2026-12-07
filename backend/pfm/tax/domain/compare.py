"""Regime comparison: the lower regime and the rupee difference."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from pfm.tax.domain.types import Computation


@dataclass(frozen=True)
class Comparison:
    lower_regime: str
    difference: Decimal


def compare(old: Computation, new: Computation) -> Comparison:
    """Ties go to the new regime (the default); the difference is never negative."""
    if old.total_tax < new.total_tax:
        return Comparison("old", new.total_tax - old.total_tax)
    return Comparison("new", old.total_tax - new.total_tax)

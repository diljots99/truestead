"""Metrics for the four optional components (research R4; Q5, Q6, Q10, Q11)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pfm.health.domain.types import Reason

BUREAU_MIN, BUREAU_MAX = Decimal(300), Decimal(900)
OLD_REPORT_DAYS = 365


def utilisation(used: Decimal, limit: Decimal) -> Decimal | Reason:
    if limit <= 0:
        return Reason.NO_ASSETS
    return used / limit


def insurance_cover(cover: Decimal, target: Decimal) -> Decimal | Reason:
    if target <= 0:
        return Reason.NO_TARGETS_SET
    return cover / target


def credit_score(
    score: Decimal, scale_min: Decimal, scale_max: Decimal
) -> tuple[Decimal, bool] | Reason:
    """Mapped proportionally from the bureau's own range to 300-900 (Q10)."""
    if scale_max <= scale_min:
        return Reason.NO_CREDIT_REPORT
    mapped = BUREAU_MIN + (score - scale_min) * (BUREAU_MAX - BUREAU_MIN) / (scale_max - scale_min)
    return mapped, False


def report_is_old(report_date: dt.date, as_of: dt.date) -> bool:
    return (as_of - report_date).days > OLD_REPORT_DAYS


def goal_progress(on_track: int, active: int) -> Decimal | Reason:
    if active <= 0:
        return Reason.NO_ACTIVE_GOALS
    return Decimal(on_track) / Decimal(active)

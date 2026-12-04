"""Goal status against its target date (OQ-3): decided by the with-assumptions projection."""

from __future__ import annotations

from enum import StrEnum

from pfm.goals.domain.projection import Outcome, Run


class Standing(StrEnum):
    AHEAD = "ahead"
    ON_TRACK = "on_track"
    BEHIND = "behind"
    OVERDUE = "overdue"
    UNKNOWN = "unknown"  # not projectable
    NONE = "none"  # no target date


def standing(
    run: Run | None,
    months_to_target: int | None,
    *,
    target_date_passed: bool,
    margin: int = 1,
) -> Standing:
    """Ahead: at least `margin` months before the target month. On track: by the target month.
    Behind: later, or never. No target date: none. No projection: unknown. Past date: overdue."""
    if months_to_target is None:
        return Standing.NONE
    if target_date_passed:
        return Standing.OVERDUE
    if run is None:
        return Standing.UNKNOWN
    if run.outcome is Outcome.ALREADY:
        return Standing.AHEAD
    if run.months is None:
        return Standing.BEHIND
    if run.months <= months_to_target - margin:
        return Standing.AHEAD
    if run.months <= months_to_target:
        return Standing.ON_TRACK
    return Standing.BEHIND

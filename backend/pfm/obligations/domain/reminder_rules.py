"""Reminder rule resolution and timing (FR-012, FR-013).

Order: the obligation's own offsets, then the obligation's own rule, then its kind's rule, then the
household rule, then the defaults 7, 2 and 0 days before and 1 day after. Reminders go out at nine
in the morning, household time.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from zoneinfo import ZoneInfo

DEFAULT_BEFORE = (7, 2, 0)
DEFAULT_AFTER = (1,)
SEND_AT = dt.time(9, 0)


@dataclass(frozen=True)
class Rule:
    offsets_before: tuple[int, ...] = DEFAULT_BEFORE
    overdue_offsets_after: tuple[int, ...] = DEFAULT_AFTER
    annual_renewal_days: int | None = None
    trial_days: int | None = None


def resolve(
    obligation_offsets: list[int] | None,
    obligation_rule: Rule | None,
    kind_rule: Rule | None,
    household_rule: Rule | None,
) -> Rule:
    base = obligation_rule or kind_rule or household_rule or Rule()
    if obligation_offsets is not None:
        return Rule(
            tuple(sorted(set(obligation_offsets), reverse=True)),
            base.overdue_offsets_after,
            base.annual_renewal_days,
            base.trial_days,
        )
    return base


def local_nine(day: dt.date, time_zone: str = "Asia/Kolkata") -> dt.datetime:
    return dt.datetime.combine(day, SEND_AT, tzinfo=ZoneInfo(time_zone))


def reminder_moments(
    due: dt.date, rule: Rule, time_zone: str = "Asia/Kolkata"
) -> list[tuple[str, int, dt.datetime]]:
    """(alert type, offset, moment) for every reminder of one occurrence."""
    before = [
        ("bill_reminder", d, local_nine(due - dt.timedelta(days=d), time_zone))
        for d in rule.offsets_before
    ]
    after = [
        ("overdue", -d, local_nine(due + dt.timedelta(days=d), time_zone))
        for d in rule.overdue_offsets_after
    ]
    return sorted(before + after, key=lambda m: m[2])

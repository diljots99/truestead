"""The premium facts F14 needs (research R18). Hints only; the tax planner decides."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal


def financial_year_bounds(fy: int) -> tuple[dt.date, dt.date]:
    """The year starting 1 April of `fy`, for example 2026 is 1 Apr 2026 to 31 Mar 2027."""
    return dt.date(fy, 4, 1), dt.date(fy + 1, 3, 31)


def age_on(born: dt.date | None, day: dt.date) -> int | None:
    if born is None:
        return None
    return day.year - born.year - ((day.month, day.day) < (born.month, born.day))


def section_hint(
    policy_type: str,
    hints: dict[str, str | None],
    relationship: str,
    age: int | None,
    senior_age: int = 60,
) -> str | None:
    base = hints.get(policy_type)
    if base != "80D":
        return base
    parents = relationship.lower() in {
        "father",
        "mother",
        "parent",
        "father-in-law",
        "mother-in-law",
    }
    if parents:
        return "80D_senior" if age is not None and age >= senior_age else "80D_parents"
    return "80D_self_family"


def premium_ratio(annual_premium: Decimal, sum_assured: Decimal | None) -> Decimal | None:
    if sum_assured is None or sum_assured == 0:
        return None
    return (annual_premium / sum_assured).quantize(Decimal("0.0001"))

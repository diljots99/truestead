"""Renewal carry-over and the upcoming-renewals read model (research R3)."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from decimal import Decimal


def next_term(
    term_start: dt.date | None, term_end: dt.date | None
) -> tuple[dt.date | None, dt.date | None]:
    """The next term starts the day after this one ends and runs for the same length."""
    if term_end is None:
        return None, None
    start = term_end + dt.timedelta(days=1)
    if term_start is None:
        return start, None
    length = (term_end - term_start).days + 1
    from pfm.insurance.domain.waiting_periods import add_months

    one_year = add_months(term_start, 12) - dt.timedelta(days=1)
    if term_end == one_year:
        return start, add_months(start, 12) - dt.timedelta(days=1)
    return start, start + dt.timedelta(days=length - 1)


@dataclass(frozen=True)
class RenewalRow:
    policy_id: str
    renewal_date: dt.date
    days_left: int
    state: str  # "upcoming" | "due_today" | "expired"


def renewal_row(policy_id: str, renewal_date: dt.date, today: dt.date) -> RenewalRow:
    days = (renewal_date - today).days
    state = "expired" if days < 0 else "due_today" if days == 0 else "upcoming"
    return RenewalRow(policy_id, renewal_date, days, state)


def carry_no_claim_bonus(percent: Decimal | None, claimed_in_term: bool) -> Decimal | None:
    """A claim in the term resets the bonus carried forward; the owner may edit it either way."""
    return Decimal(0) if claimed_in_term and percent is not None else percent

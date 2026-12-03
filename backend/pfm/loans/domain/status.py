"""Status words for a loan's figures (research R3, R4). Unknown is never shown as zero."""

from __future__ import annotations

import datetime as dt

VERIFIED = "Verified"
DERIVED = "Derived"
UNKNOWN = "Unknown"

UPCOMING = "upcoming"
PAID = "paid"
BOUNCED = "bounced"
OVERDUE = "overdue"


def outstanding_status(
    *,
    has_basis: bool,
    verified_through: dt.date | None,
    as_of: dt.date,
    moved_since_verification: bool,
) -> str:
    """Verified when a reconciled statement covers the date, or nothing posted since it;
    Derived when there is an opening balance or a disbursal; Unknown otherwise."""
    if verified_through is not None and (verified_through >= as_of or not moved_since_verification):
        return VERIFIED
    return DERIVED if has_basis else UNKNOWN


def emi_status(*, due: dt.date, today: dt.date, paid: bool, bounced: bool) -> str:
    """`paid` needs a matched entry (SC-006). A bounce without a later payment stays `bounced`
    until the due date is long past; overdue is the due date passed with nothing matched."""
    if paid:
        return PAID
    if bounced:
        return BOUNCED
    return OVERDUE if due < today else UPCOMING

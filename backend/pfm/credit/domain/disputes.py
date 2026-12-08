"""Corrected-item rules for a dispute (research R17): has a newer report fixed the subject?"""

from __future__ import annotations

from decimal import Decimal


def account_corrected(subject_key_present: bool, now_matched: bool) -> bool:
    """An unknown account is corrected when it is gone from the report or is now matched."""
    return (not subject_key_present) or now_matched


def late_month_corrected(account_present: bool, days_past_due: int | None) -> bool:
    return (not account_present) or (days_past_due or 0) == 0


def adverse_corrected(account_present: bool, status_class: str | None) -> bool:
    return (not account_present) or status_class != "adverse"


def balance_corrected(
    account_present: bool, difference: Decimal | None, tolerance: Decimal
) -> bool:
    return (not account_present) or (difference is not None and abs(difference) <= tolerance)


def enquiry_corrected(enquiry_present: bool) -> bool:
    return not enquiry_present


def subjects_valid(
    flag_id: object | None, enquiry_id: object | None, account_id: object | None
) -> bool:
    """Exactly one subject must be set (also a database check)."""
    return sum(x is not None for x in (flag_id, enquiry_id, account_id)) == 1

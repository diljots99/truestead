"""Refresh and dispute-review reminders through the `Reminders` port (research R11, T096).

The text carries no score, account, lender or amount: only that a report or a review is due, with
the member's display name. Until the reminder service registers, a null adapter shows the due dates
on the overview instead.
"""

from __future__ import annotations

import datetime as dt
import uuid

from pfm.credit.application import ports, settings
from pfm.credit.infrastructure.models import BureauReport, Dispute

REFRESH = "credit_report_refresh"
DISPUTE_REVIEW = "credit_dispute_review"


def add_months(day: dt.date, months: int) -> dt.date:
    index = day.month - 1 + months
    year, month = day.year + index // 12, index % 12 + 1
    last = (dt.date(year + (month == 12), month % 12 + 1, 1) - dt.timedelta(days=1)).day
    return dt.date(year, month, min(day.day, last))


def next_refresh_due(member_id: uuid.UUID) -> dt.date | None:
    latest = (
        BureauReport.objects.filter(member_id=member_id, state="recorded")
        .order_by("-report_date")
        .values_list("report_date", flat=True)
        .first()
    )
    return add_months(latest, settings.refresh_months(member_id)) if latest else None


def next_dispute_review(member_id: uuid.UUID) -> dt.date | None:
    last = (
        Dispute.objects.filter(member_id=member_id, status="open")
        .order_by("last_reviewed_on")
        .values_list("last_reviewed_on", flat=True)
        .first()
    )
    interval = settings.get().dispute_review_interval_days
    return last + dt.timedelta(days=interval) if last else None


def reschedule(member_id: uuid.UUID) -> None:
    """Set or cancel both reminders for a member from the stored facts."""
    name = ports.directory().display_name(member_id)
    service = ports.reminders()
    due = next_refresh_due(member_id)
    if due is None:
        service.cancel(REFRESH, member_id)
    else:
        service.schedule(REFRESH, member_id, due, f"A new credit report is due for {name}.")
    review = next_dispute_review(member_id)
    if review is None:
        service.cancel(DISPUTE_REVIEW, member_id)
    else:
        service.schedule(
            DISPUTE_REVIEW, member_id, review, f"A credit dispute review is due for {name}."
        )

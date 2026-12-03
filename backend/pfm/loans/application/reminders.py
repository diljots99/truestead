"""Reminders for F10 as events: interest due and commitment targets (US7). Loan id, kind and date
only: never a loan number, never an amount (Principle X)."""

from __future__ import annotations

import datetime as dt

from pfm.identity.application.membership import current_tenant
from pfm.loans.application import core, events, ports
from pfm.loans.application import settings as loan_settings
from pfm.loans.infrastructure.models import Loan, PrivateLoanTerms


def publish_due(day: dt.date | None = None) -> int:
    """Raise a reminder for each private loan whose target date is within its lead time."""
    today = day or core.today()
    sent = 0
    for terms in PrivateLoanTerms.objects.select_related("loan").filter(target_date__isnull=False):
        loan = terms.loan
        if loan.lifecycle != Loan.Lifecycle.ACTIVE or terms.target_date is None:
            continue
        lead = (
            terms.reminder_lead_days
            if terms.reminder_lead_days is not None
            else loan_settings.get().reminder_lead_days_target
        )
        if 0 <= (terms.target_date - today).days <= lead:
            ports.alerts().publish(
                events.LoanReminder(
                    current_tenant().id, loan.id, "commitment", terms.target_date, lead
                )
            )
            sent += 1
    return sent

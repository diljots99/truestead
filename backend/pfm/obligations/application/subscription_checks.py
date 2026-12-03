"""Detection for subscriptions (US8, FR-028, OQ-6): price change, charge after cancellation,
missing renewal. Price changes are recorded from the matched charge and raised as an alert; the
owner can correct them.
"""

from __future__ import annotations

import datetime as dt

from pfm.audit.application.services import SYSTEM
from pfm.common.clock import get_clock, household_today
from pfm.identity.application.membership import owner_actor
from pfm.notifications.application import publish
from pfm.obligations.application import reminders, subscriptions, visibility
from pfm.obligations.infrastructure.models import (
    ObligationMatch,
    Occurrence,
    Subscription,
    SubscriptionAlertState,
)

MISSING_AFTER_DAYS = 7


def _alert(sub: Subscription, kind: str, occ: Occurrence | None, text: str) -> bool:
    """Open one alert per (subscription, kind, occurrence) and tell the people concerned."""
    row, created = SubscriptionAlertState.objects.get_or_create(
        subscription=sub,
        kind=kind,
        occurrence=occ,
        state="open",
        defaults={"detail": {"text": text}},
    )
    if not created:
        return False
    now = get_clock().now()
    responsible = visibility.latest_terms(sub.obligation_id).responsible_person_id
    for member in {responsible, *reminders.owner_ids()}:
        if reminders.reachable(member):  # pragma: no branch
            publish.publish_alert(
                member,
                "subscription",
                now,
                [{"ref_type": "subscription", "ref_id": sub.id}],
                f"sub:{row.id}:{member}",
            )
    return True


def on_match(match: ObligationMatch) -> None:
    """A charge matched a subscription occurrence: look for a price change or a late charge."""
    occ = match.occurrence
    sub = Subscription.objects.filter(obligation_id=occ.obligation_id).first()
    if sub is None:
        return
    if sub.status == "cancelled" and sub.cancelled_on and occ.due_date > sub.cancelled_on:
        _alert(sub, "charged_after_cancel", occ, "A charge was made after you cancelled.")
        return
    price = subscriptions.current_price(sub).price
    if match.amount != price and sub.status in ("active", "trial"):
        owner = owner_actor()
        subscriptions.set_price(owner, SYSTEM, sub, match.amount, occ.due_date, "detected_charge")  # type: ignore[arg-type]
        _alert(sub, "price_change", occ, f"The price changed from {price} to {match.amount}.")


def check_missing(today: dt.date | None = None) -> int:
    """Daily: a renewal that is a week late with no payment raises a question for the owner."""
    day = today or household_today()
    raised = 0
    cutoff = day - dt.timedelta(days=MISSING_AFTER_DAYS)
    for sub in Subscription.objects.filter(status="active"):
        late = Occurrence.objects.filter(
            obligation_id=sub.obligation_id, due_date__lte=cutoff, state="expected"
        ).select_related("obligation", "terms")
        for occ in late:
            if not occ.matches.filter(state="active").exists() and _alert(
                sub,
                "renewal_missing",
                occ,
                f"The {sub.provider} renewal was not charged. Did you cancel or move it?",
            ):
                raised += 1
    return raised


def daily(today: dt.date | None = None) -> int:
    day = today or household_today()
    for sub in Subscription.objects.filter(status="trial"):
        subscriptions.schedule_trial_reminder(sub)
    return check_missing(day)

"""Reminder scheduling (FR-012, FR-013, FR-013a, research R8).

Alerts are created per occurrence from the effective rule and cancelled with a reason the moment
the occurrence is paid, waived, skipped or covered. At send time the notifications module asks
`resolve_occurrence` whether each item is still due, so a late cancel can never produce a reminder
for something already paid (SC-004).
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from pfm.common.clock import get_clock, household_today
from pfm.identity.application.membership import Membership
from pfm.notifications.application import publish
from pfm.notifications.application.ports import ItemFacts, ResolvedItem
from pfm.obligations.application import read_model
from pfm.obligations.domain import reminder_rules as rr
from pfm.obligations.infrastructure.models import (
    Obligation,
    Occurrence,
    ReminderRule,
)

REASONS = {
    "paid": "paid",
    "paid_in_advance": "covered",
    "waived": "waived",
    "cancelled": "cancelled",
    "skipped": "skipped",
}


def _rule(row: ReminderRule | None) -> rr.Rule | None:
    if row is None:
        return None
    return rr.Rule(
        tuple(row.offsets_before),
        tuple(row.overdue_offsets_after),
        row.annual_renewal_days,
        row.trial_days,
    )


def rule_for(obligation: Obligation, offsets: list[int] | None) -> rr.Rule:
    rules = ReminderRule.objects.all()
    own = rules.filter(scope="obligation", scope_ref=str(obligation.id)).first()
    kind = rules.filter(scope="kind", scope_ref=obligation.kind).first()
    house = rules.filter(scope="household").first()
    return rr.resolve(offsets, _rule(own), _rule(kind), _rule(house))


def reachable(person_id: uuid.UUID) -> bool:
    """A person can be reminded only if they have a login (OQ-7)."""
    return Membership.objects.filter(person_id=person_id, active=True).exists()


def owner_ids() -> list[uuid.UUID]:
    return list(
        Membership.objects.filter(role="owner", active=True).values_list("person_id", flat=True)
    )


def key(occ_id: uuid.UUID, offset: int, member: uuid.UUID) -> str:
    return f"reminder:{occ_id}:{offset}:{member}"


def _is_open(occ: Occurrence, today: dt.date) -> bool:
    status = read_model.summaries([occ], today)[0]["status"]
    return status in ("expected", "received", "overdue", "partly_paid")


def schedule_occurrence(occ: Occurrence, today: dt.date | None = None) -> int:
    """Create the reminders still ahead for one occurrence. Returns how many alerts exist."""
    now = get_clock().now()
    today = today or household_today()
    ob, terms = occ.obligation, occ.terms
    if ob.state != "active" or not _is_open(occ, today):
        return 0
    rule = rule_for(ob, terms.reminder_offsets)
    if (
        ob.kind == "subscription"
        and terms.schedule_kind == "yearly"
        and rule.annual_renewal_days is None
    ):
        rule = rr.Rule(rule.offsets_before, rule.overdue_offsets_after, 10, rule.trial_days)
    if rule.annual_renewal_days and terms.schedule_kind == "yearly":
        rule = rr.Rule(
            (rule.annual_renewal_days, 0),
            rule.overdue_offsets_after,
            rule.annual_renewal_days,
            rule.trial_days,
        )
    owners = owner_ids()
    responsible = terms.responsible_person_id
    count = 0
    for alert_type, offset, moment in rr.reminder_moments(occ.due_date, rule):
        if moment < now:
            continue  # moments already behind us are not invented
        if ob.kind == "subscription" and alert_type == "bill_reminder":
            alert_type = "renewal_trial"
        recipients = [responsible] if reachable(responsible) else []
        if alert_type == "overdue" and ob.notify_owner_when_overdue:
            recipients += [o for o in owners if o not in recipients]
        for member in recipients:
            publish.publish_alert(
                member,
                alert_type,
                moment,
                [{"ref_type": "occurrence", "ref_id": occ.id}],
                key(occ.id, offset, member),
            )
            count += 1
    if not reachable(responsible) and ob.state == "active":
        notify_unreachable(ob, now)
    return count


def notify_unreachable(ob: Obligation, now: dt.datetime) -> None:
    """Tell the owner once that nobody who can be reached is responsible (OQ-7, T154)."""
    for owner in owner_ids():
        publish.notify_in_app_once(
            owner,
            f"unreachable:{ob.id}:{owner}",
            f"Nobody can be reminded about {ob.payee_label}",
            "The person responsible has no login, so reminders cannot reach them. "
            "You will be told if it goes overdue.",
            f"/obligations/{ob.id}",
            now,
        )


def schedule_obligation(ob: Obligation, today: dt.date | None = None) -> None:
    for occ in ob.occurrences.filter(state__in=["expected", "received"]).select_related(
        "terms", "obligation"
    ):
        schedule_occurrence(occ, today)


def cancel_occurrence(occ: Occurrence, reason: str) -> int:
    return publish.cancel_alerts(f"reminder:{occ.id}:", reason)


def resolve_occurrence(ref_id: uuid.UUID) -> ResolvedItem:
    """Live status of one occurrence for the dispatcher (send-time re-check)."""
    occ = Occurrence.objects.select_related("obligation", "terms").filter(id=ref_id).first()
    if occ is None:
        return ResolvedItem(False, "cancelled")
    today = household_today()
    summary = read_model.summaries([occ], today)[0]
    status = summary["status"]
    if status in REASONS:
        return ResolvedItem(False, REASONS[status])
    amount = summary["remainder"] or summary["amount"]
    return ResolvedItem(
        True,
        None,
        ItemFacts(
            occ.due_date, occ.obligation.payee_label, Decimal(amount["amount"]) if amount else None
        ),
    )


def resolve_obligation(ref_id: uuid.UUID) -> ResolvedItem:
    ob = Obligation.objects.filter(id=ref_id).first()
    return ResolvedItem(
        bool(ob and ob.state == "active"),
        None if ob else "cancelled",
        ItemFacts(payee=ob.payee_label if ob else None),
    )

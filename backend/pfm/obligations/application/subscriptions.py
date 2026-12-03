"""Subscriptions: an obligation plus the facts about the service (US8, FR-027).

The obligation carries the schedule and the occurrences; the subscription adds provider, plan,
status and price history. Annualised cost is computed, never stored.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor
from pfm.common.api.paging import paginate
from pfm.common.clock import household_today
from pfm.common.money import Money
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.obligations.application import audit_events as ae
from pfm.obligations.application import ports, read_model, reminders, visibility
from pfm.obligations.application.dto import ObligationData, TermsData
from pfm.obligations.domain import subscription_cost
from pfm.obligations.infrastructure.models import (
    Occurrence,
    Subscription,
    SubscriptionAlertState,
    SubscriptionPriceVersion,
)

STATUSES = ("trial", "active", "paused", "cancelled")
ALLOWED = {
    "trial": {"active", "cancelled"},
    "active": {"paused", "cancelled"},
    "paused": {"active", "cancelled"},
    "cancelled": {"active"},
}
COUNTED = ("trial", "active")


def current_price(sub: Subscription, on: dt.date | None = None) -> SubscriptionPriceVersion:
    """The price in force on `on` (today by default); before any version starts, the first one."""
    day = on or household_today()
    row = (
        sub.prices.filter(effective_from__lte=day)
        .order_by("-effective_from", "-created_at")
        .first()
    )
    return row or sub.prices.order_by("effective_from", "created_at").first()  # type: ignore[return-value]


def annualised(sub: Subscription) -> Decimal:
    terms = visibility.latest_terms(sub.obligation_id)
    return subscription_cost.annualised(
        current_price(sub).price, terms.schedule_kind, terms.interval_n
    )


def next_renewal(sub: Subscription, today: dt.date) -> dt.date | None:
    row = (
        Occurrence.objects.filter(
            obligation_id=sub.obligation_id, due_date__gte=today, state__in=["expected", "received"]
        )
        .order_by("due_date")
        .first()
    )
    return row.due_date if row else None


def sub_json(sub: Subscription) -> dict[str, Any]:
    terms = visibility.latest_terms(sub.obligation_id)
    price = current_price(sub)
    cur = price.currency
    return {
        "id": str(sub.id),
        "obligation_id": str(sub.obligation_id),
        "provider": sub.provider,
        "plan": sub.plan,
        "status": sub.status,
        "price": read_model.money_json(price.price, cur),
        "price_history": [
            {
                "effective_from": p.effective_from.isoformat(),
                "price": read_model.money_json(p.price, cur),
                "source": p.source,
            }
            for p in sub.prices.order_by("effective_from", "created_at")
        ],
        "frequency": terms.schedule_kind,
        "next_renewal": read_model.iso(next_renewal(sub, household_today())),
        "trial_ends_on": read_model.iso(sub.trial_ends_on),
        "cancelled_on": read_model.iso(sub.cancelled_on),
        "payment_method_label": sub.payment_method_label,
        "annualised_cost": {"amount": Money(annualised(sub), cur).as_string(), "currency": cur},
        "open_alerts": [
            {"id": str(a.id), "kind": a.kind, "detail": str(a.detail.get("text", ""))}
            for a in sub.alerts.filter(state="open")
        ],
    }


def get(actor: Actor, subscription_id: uuid.UUID) -> Subscription:
    sub = Subscription.objects.select_related("obligation").filter(id=subscription_id).first()
    if sub is None or not visibility.can_see(actor, sub.obligation_id):
        raise NotVisible("No such subscription.")
    return sub  # type: ignore[no-any-return]


def listing(actor: Actor, status: str | None, cursor: str | None) -> dict[str, Any]:
    qs = Subscription.objects.filter(
        obligation__in=visibility.visible_obligations(actor)
    ).select_related("obligation")
    if status:
        qs = qs.filter(status=status)
    rows = list(qs.order_by("provider", "id"))
    total = sum((annualised(s) for s in rows if s.status in COUNTED), Decimal(0))
    page: list[Subscription]
    page, nxt = paginate(rows, cursor)
    return {
        "items": [sub_json(s) for s in page],
        "yearly_total": {"amount": Money(total, "INR").as_string(), "currency": "INR"},
        "next_cursor": nxt,
    }


@transaction.atomic
def create(
    actor: Actor,
    audit: AuditActor,
    *,
    provider: str | None,
    plan: str | None,
    price: Decimal | None,
    currency: str,
    status: str,
    started_on: dt.date | None,
    trial_ends_on: dt.date | None,
    payment_method_label: str | None,
    category_id: uuid.UUID | None,
    terms: TermsData,
    proposal_id: uuid.UUID | None = None,
) -> Subscription:
    from pfm.obligations.application import obligations

    if proposal_id is not None:
        proposal = ports.proposals().get(proposal_id)
        if proposal is None:
            raise Problem("That suggestion is no longer available.", code="unknown_proposal")
        provider, price = (
            provider or proposal.provider,
            price if price is not None else proposal.amount,
        )
    if not provider or price is None:
        raise Problem("Enter the provider and the price.", code="validation_error")
    if status not in ("trial", "active"):
        raise Problem("A new subscription is on trial or active.", code="invalid_status")
    terms.amount, terms.currency = price, currency
    terms.amount_is_fixed = True
    ob = obligations.create(
        actor,
        audit,
        ObligationData(
            "subscription",
            provider,
            terms,
            category_id=category_id,
            source="subscription_proposal" if proposal_id else "manual",
            source_ref=proposal_id,
            confirm_duplicate=True,
        ),
    )
    sub = Subscription.objects.create(
        obligation=ob,
        provider=provider,
        plan=plan,
        status=status,
        started_on=started_on,
        trial_ends_on=trial_ends_on,
        payment_method_label=payment_method_label,
        proposal_ref=proposal_id,
    )
    SubscriptionPriceVersion.objects.create(
        subscription=sub,
        effective_from=terms.effective_from,
        price=price,
        currency=currency,
        source="owner",
    )
    schedule_trial_reminder(sub)
    ae.audit(
        ae.SUBSCRIPTION_CHANGED,
        "subscription",
        sub.id,
        None,
        {"provider": provider, "status": status},
        audit,
    )
    return sub  # type: ignore[no-any-return]


def _terms_with_price(sub: Subscription, price: Decimal, on: dt.date) -> TermsData:
    t = visibility.latest_terms(sub.obligation_id)
    return TermsData(
        effective_from=on,
        schedule_kind=t.schedule_kind,
        anchor_date=t.anchor_date,
        responsible_person_id=t.responsible_person_id,
        payment_method=t.payment_method,
        amount=price,
        estimate=t.estimate,
        currency=t.currency,
        interval_n=t.interval_n,
        paying_account_id=t.paying_account_id,
        reminder_offsets=t.reminder_offsets,
        amount_is_fixed=True,
    )


def set_price(
    actor: Actor, audit: AuditActor, sub: Subscription, price: Decimal, on: dt.date, source: str
) -> None:
    from pfm.obligations.application import obligations

    cur = current_price(sub).currency
    SubscriptionPriceVersion.objects.create(
        subscription=sub, effective_from=on, price=price, currency=cur, source=source
    )
    if sub.obligation.state == "active":
        obligations.change_terms(actor, audit, sub.obligation, _terms_with_price(sub, price, on))


@transaction.atomic
def update(actor: Actor, audit: AuditActor, sub: Subscription, d: dict[str, Any]) -> Subscription:
    from pfm.obligations.application import obligations

    today = household_today()
    before = {"status": sub.status, "plan": sub.plan}
    if "plan" in d:
        sub.plan = d["plan"]
    if "trial_ends_on" in d:
        sub.trial_ends_on = d["trial_ends_on"]
    new_status = d.get("status", sub.status)
    if new_status != sub.status:
        if new_status not in ALLOWED[sub.status]:
            raise Conflict(f"A {sub.status} subscription cannot become {new_status}.")
        if new_status == "cancelled":
            on = d.get("cancelled_on")
            if on is None:
                raise Problem("Say the date it was cancelled.", code="cancel_date_required")
            sub.cancelled_on = on
            obligations.end(actor, audit, sub.obligation, on)
        elif sub.status == "cancelled":  # a restart: new price version, obligation active again
            sub.cancelled_on = None
            ob = sub.obligation
            ob.state, ob.ended_on = "active", None
            ob.save()
            price = d["price"] if d.get("price") is not None else current_price(sub).price
            sub.status = new_status
            sub.save()
            set_price(actor, audit, sub, price, today, "owner")
            for occ in ob.occurrences.filter(state="cancelled", waive_reason="The series ended"):
                if occ.due_date >= today:  # pragma: no branch
                    occ.state, occ.waive_reason = "expected", None
                    occ.save()
        elif new_status == "paused":
            for occ in sub.obligation.occurrences.filter(state="expected", due_date__gte=today):
                reminders.cancel_occurrence(occ, "skipped")
        sub.status = new_status
    sub.save()
    changed = d.get("price") is not None and d["price"] != current_price(sub).price
    if changed and new_status != "cancelled" and before["status"] != "cancelled":
        set_price(actor, audit, sub, d["price"], today, "owner")
    if sub.status == "active" and before["status"] == "paused":
        reminders.schedule_obligation(sub.obligation, today)
    schedule_trial_reminder(sub)
    ae.audit(
        ae.SUBSCRIPTION_CHANGED,
        "subscription",
        sub.id,
        before,
        {"status": sub.status, "plan": sub.plan},
        audit,
    )
    return sub


def schedule_trial_reminder(sub: Subscription) -> None:
    """A trial-ending reminder `trial_days` before the trial ends (default 3)."""
    from pfm.common.clock import get_clock
    from pfm.notifications.application import publish
    from pfm.obligations.domain.reminder_rules import local_nine

    if sub.status != "trial" or sub.trial_ends_on is None:
        return
    rule = reminders.rule_for(sub.obligation, None)
    days = rule.trial_days if rule.trial_days is not None else 3
    when = local_nine(sub.trial_ends_on - dt.timedelta(days=days))
    if when < get_clock().now():
        return
    for member in {
        visibility.latest_terms(sub.obligation_id).responsible_person_id,
        *reminders.owner_ids(),
    }:
        if reminders.reachable(member):
            publish.publish_alert(
                member,
                "renewal_trial",
                when,
                [{"ref_type": "subscription", "ref_id": sub.id}],
                f"trial:{sub.id}:{sub.trial_ends_on}:{member}",
            )


@transaction.atomic
def answer_alert(
    actor: Actor, audit: AuditActor, alert_id: uuid.UUID, answer: str, new_price: Decimal | None
) -> Subscription:
    alert = (
        SubscriptionAlertState.objects.select_related("subscription__obligation")
        .filter(id=alert_id, state="open")
        .first()
    )
    if alert is None or not visibility.can_see(actor, alert.subscription.obligation_id):
        raise NotVisible("No such alert.")
    sub = alert.subscription
    if answer not in ("cancelled", "moved", "acknowledged", "ignored"):
        raise Problem("Choose cancelled, moved, acknowledged or ignored.", code="invalid_answer")
    if alert.kind == "renewal_missing" and answer in ("cancelled", "moved"):
        update(actor, audit, sub, {"status": "cancelled", "cancelled_on": household_today()})
    if new_price is not None and sub.status != "cancelled":
        on = alert.occurrence.due_date if alert.occurrence_id else household_today()
        set_price(actor, audit, sub, new_price, on, "owner")
    alert.state, alert.owner_answer = "resolved", answer
    alert.save()
    return Subscription.objects.get(id=sub.id)  # type: ignore[no-any-return]


def resolve_for_alert(ref_id: uuid.UUID) -> Any:
    """Send-time check for subscription alerts: a cancelled subscription raises no trial notice."""
    from pfm.notifications.application.ports import ItemFacts, ResolvedItem

    sub = Subscription.objects.filter(id=ref_id).first()
    if sub is None:
        return ResolvedItem(False, "cancelled")
    return ResolvedItem(
        True, None, ItemFacts(sub.trial_ends_on, sub.provider, current_price(sub).price)
    )

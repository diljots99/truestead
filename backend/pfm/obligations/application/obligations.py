"""Obligation services: create, change terms, update, end, skip, waive, restore (FR-001..FR-004).

Terms are append-only: a change adds a version and rewrites only open future occurrences. Past
occurrences and everything that was matched, received or covered keep their history.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from django.db import transaction

from pfm.accounts.application import obligation_port
from pfm.audit.application.services import AuditActor
from pfm.common import fieldcrypt
from pfm.common.clock import household_today
from pfm.common.problems import Conflict, NotVisible, Problem
from pfm.identity.application.membership import Actor, active_person_name
from pfm.obligations.application import audit_events as ae
from pfm.obligations.application import duplicates, generation, read_model, reminders, visibility
from pfm.obligations.application.dto import (
    KINDS,
    PAYMENT_METHODS,
    SOURCES,
    ObligationData,
    TermsData,
)
from pfm.obligations.domain import duplicates as scoring
from pfm.obligations.domain import schedule
from pfm.obligations.infrastructure.models import Obligation, ObligationTerms, Occurrence


def _bad(message: str, code: str = "invalid") -> Problem:
    return Problem(message, code=code)


def validate_terms(t: TermsData, actor: Actor | None = None) -> None:
    if t.schedule_kind not in schedule.KINDS:
        raise _bad("Choose how often this repeats.", "invalid_schedule")
    if t.schedule_kind == "every_n_months" and not (t.interval_n and 1 <= t.interval_n <= 60):
        raise _bad("Enter every how many months (1 to 60).", "invalid_schedule")
    if t.payment_method not in PAYMENT_METHODS:
        raise _bad("Choose how this is paid.", "invalid_payment_method")
    if t.amount is not None and t.amount < 0:
        raise _bad("The amount cannot be negative.", "invalid_amount")
    if t.amount_is_fixed and t.amount is None:
        raise _bad("A fixed amount needs an amount.", "invalid_amount")
    if t.reminder_offsets is not None and not all(0 <= o <= 60 for o in t.reminder_offsets):
        raise _bad("Reminders can be 0 to 60 days before.", "invalid_reminder")
    if active_person_name(t.responsible_person_id) is None:
        raise _bad("Choose who is responsible.", "invalid_person")
    if t.paying_account_id is not None:
        ok = obligation_port.exists(t.paying_account_id) and (
            actor is None
            or actor.is_owner
            or t.paying_account_id in obligation_port.visible_ids(actor)
        )
        if not ok:
            raise _bad("Choose an account you can see.", "invalid_account")


def _terms_row(obligation: Obligation, t: TermsData, by: str) -> ObligationTerms:
    return ObligationTerms.objects.create(  # type: ignore[no-any-return]
        obligation=obligation,
        effective_from=t.effective_from,
        amount=t.amount,
        estimate=t.estimate,
        currency=t.currency,
        schedule_kind=t.schedule_kind,
        interval_n=t.interval_n,
        anchor_date=t.anchor_date,
        paying_account_id=t.paying_account_id,
        payment_method=t.payment_method,
        responsible_person_id=t.responsible_person_id,
        reminder_offsets=t.reminder_offsets,
        amount_is_fixed=t.amount_is_fixed,
        created_by=by,
    )


def _index(consumer_number: str | None) -> bytes | None:
    return fieldcrypt.blind_index("consumer", consumer_number) if consumer_number else None


@transaction.atomic
def create(actor: Actor, audit: AuditActor, data: ObligationData) -> Obligation:
    if data.kind not in KINDS:
        raise _bad("Choose what kind of bill this is.", "invalid_kind")
    if data.source not in SOURCES:
        raise _bad("Unknown source.", "invalid_source")
    if not data.payee_label.strip():
        raise _bad("Enter who this is paid to.", "invalid_payee")
    validate_terms(data.terms, actor)
    candidate = Obligation(
        kind=data.kind,
        payee_label=data.payee_label.strip(),
        linked_type=data.linked_type,
        linked_id=data.linked_id,
        watched_sender=data.watched_sender,
        consumer_ref_index=_index(data.consumer_number),
    )
    probable = duplicates.find(
        scoring.Facts(
            data.kind,
            candidate.payee_label,
            data.terms.amount,
            (data.linked_type, str(data.linked_id))
            if data.linked_type and data.linked_id
            else None,
            data.watched_sender,
            _index(data.consumer_number),
        )
    )
    if probable and not data.confirm_duplicate:
        raise duplicates.DuplicateFound(
            "You may already be tracking this. Check before adding it again.",
            candidates=[
                {"id": str(o.id), "obligation_a": str(o.id), "obligation_b": None, "reasons": r}
                for o, r in probable
            ],
        )
    ob = Obligation.objects.create(
        kind=data.kind,
        payee_label=candidate.payee_label,
        payee_counterparty=data.payee_counterparty,
        category_id=data.category_id,
        source=data.source,
        source_ref=data.source_ref,
        owner_module=data.owner_module,
        linked_type=data.linked_type,
        linked_id=data.linked_id,
        property_label=data.property_label,
        watched_sender=data.watched_sender,
        consumer_ref_index=candidate.consumer_ref_index,
        notify_owner_when_overdue=data.notify_owner_when_overdue,
        created_by=str(actor.user_id),
    )
    _terms_row(ob, data.terms, str(actor.user_id))
    today = household_today()
    generation.generate(ob, today, backfill=True)
    reminders.schedule_obligation(ob, today)
    duplicates.record(ob, probable)
    ae.audit(ae.OBLIGATION_CREATED, "obligation", ob.id, None, snapshot(ob), audit)
    return ob  # type: ignore[no-any-return]


def snapshot(ob: Obligation) -> dict[str, Any]:
    return {
        "kind": ob.kind,
        "payee_label": ob.payee_label,
        "source": ob.source,
        "state": ob.state,
        "property_label": ob.property_label,
    }


@transaction.atomic
def change_terms(actor: Actor, audit: AuditActor, ob: Obligation, t: TermsData) -> None:
    if ob.state != "active":
        raise Conflict("This obligation has ended.")
    validate_terms(t, actor)
    previous = visibility.latest_terms(ob.id)
    _terms_row(ob, t, str(actor.user_id))
    today = household_today()
    generation.regenerate_from(ob, t.effective_from, today)
    reminders.schedule_obligation(ob, today)
    ae.audit(
        ae.OBLIGATION_UPDATED,
        "obligation",
        ob.id,
        {"amount": str(previous.amount), "schedule": previous.schedule_kind},
        {
            "amount": str(t.amount),
            "schedule": t.schedule_kind,
            "effective_from": str(t.effective_from),
        },
        audit,
    )


@transaction.atomic
def update(actor: Actor, audit: AuditActor, ob: Obligation, fields: dict[str, Any]) -> Obligation:
    before = snapshot(ob)
    simple = (
        "payee_label",
        "category_id",
        "property_label",
        "notify_owner_when_overdue",
        "watched_sender",
    )
    for name in simple:
        if name in fields:
            setattr(ob, name, fields[name])
    if fields.get("consumer_number"):
        ob.consumer_ref_index = _index(fields["consumer_number"])
    ob.save()
    new_terms = fields.get("new_terms")
    if new_terms is not None:
        change_terms(actor, audit, ob, new_terms)
    ae.audit(ae.OBLIGATION_UPDATED, "obligation", ob.id, before, snapshot(ob), audit)
    return ob


@transaction.atomic
def end(actor: Actor, audit: AuditActor, ob: Obligation, ended_on: dt.date) -> Obligation:
    ob.state, ob.ended_on = "ended", ended_on
    ob.save()
    for occ in ob.occurrences.filter(due_date__gt=ended_on, state="expected"):
        occ.state, occ.waive_reason = "cancelled", "The series ended"
        occ.save()
        generation.log(occ, "cancelled", {"reason": "series_ended"}, str(actor.user_id))
        reminders.cancel_occurrence(occ, "cancelled")
    ae.audit(ae.OBLIGATION_ENDED, "obligation", ob.id, None, {"ended_on": str(ended_on)}, audit)
    return ob


def get_occurrence(actor: Actor, occurrence_id: uuid.UUID) -> Occurrence:
    occ = Occurrence.objects.select_related("obligation", "terms").filter(id=occurrence_id).first()
    if occ is None or not visibility.can_see(actor, occ.obligation_id):
        raise NotVisible("No such occurrence.")
    return occ  # type: ignore[no-any-return]


def _guard_unmatched(occ: Occurrence) -> None:
    if (
        occ.matches.filter(state="active").exists()
        or occ.coverage_items.filter(active=True).exists()
    ):
        raise Conflict("This has a payment against it. Un-match it first.")


def _set_state(
    actor: Actor,
    audit: AuditActor,
    occ: Occurrence,
    state: str,
    reason: str | None,
    event: str,
    action: str,
    cancel_reason: str,
) -> Occurrence:
    _guard_unmatched(occ)
    before = occ.state
    occ.state, occ.waive_reason = state, reason
    occ.save()
    generation.log(occ, event, {"from": before, "reason": reason}, str(actor.user_id))
    reminders.cancel_occurrence(occ, cancel_reason)
    ae.audit(action, "occurrence", occ.id, {"state": before}, {"state": state}, audit)
    return occ


@transaction.atomic
def skip(actor: Actor, audit: AuditActor, occ: Occurrence) -> Occurrence:
    return _set_state(
        actor, audit, occ, "skipped", None, "skipped", ae.OCCURRENCE_SKIPPED, "skipped"
    )


@transaction.atomic
def waive(
    actor: Actor, audit: AuditActor, occ: Occurrence, outcome: str, reason: str
) -> Occurrence:
    if outcome not in ("waived", "cancelled"):
        raise _bad("Choose waived or cancelled.", "invalid_outcome")
    if not reason.strip():
        raise _bad("Say why, so it is clear later.", "reason_required")
    return _set_state(
        actor, audit, occ, outcome, reason.strip(), outcome, ae.OCCURRENCE_WAIVED, outcome
    )


@transaction.atomic
def restore(actor: Actor, audit: AuditActor, occ: Occurrence) -> Occurrence:
    if occ.state not in ("skipped", "waived", "cancelled"):
        raise Conflict("Only a skipped, waived or cancelled item can be restored.")
    before = occ.state
    has_bill = hasattr(occ, "bill")
    occ.state, occ.waive_reason = ("received" if has_bill else "expected"), None
    occ.save()
    generation.log(occ, "restored", {"from": before}, str(actor.user_id))
    reminders.schedule_occurrence(occ)
    ae.audit(
        ae.OCCURRENCE_RESTORED, "occurrence", occ.id, {"state": before}, {"state": occ.state}, audit
    )
    return occ


def list_for_obligation(actor: Actor, obligation_id: uuid.UUID) -> Any:
    visibility.get_obligation(actor, obligation_id)
    return (
        Occurrence.objects.filter(obligation_id=obligation_id)
        .select_related("obligation", "terms")
        .order_by("due_date")
    )


def terms_json(t: ObligationTerms) -> dict[str, Any]:
    return {
        "effective_from": t.effective_from.isoformat(),
        "amount": read_model.money_json(t.amount, t.currency),
        "estimate": read_model.money_json(t.estimate, t.currency),
        "amount_is_fixed": t.amount_is_fixed,
        "schedule_kind": t.schedule_kind,
        "interval_n": t.interval_n,
        "anchor_date": t.anchor_date.isoformat(),
        "paying_account_id": str(t.paying_account_id) if t.paying_account_id else None,
        "payment_method": t.payment_method,
        "responsible_person_id": str(t.responsible_person_id),
        "reminder_offsets": list(t.reminder_offsets) if t.reminder_offsets is not None else None,
    }


def obligation_json(ob: Obligation) -> dict[str, Any]:
    return {
        "id": str(ob.id),
        "kind": ob.kind,
        "payee_label": ob.payee_label,
        "category_id": str(ob.category_id) if ob.category_id else None,
        "source": ob.source,
        "owned_by_other_feature": ob.owner_module is not None,
        "linked": {"type": ob.linked_type, "id": str(ob.linked_id)} if ob.linked_type else None,
        "property_label": ob.property_label,
        "notify_owner_when_overdue": ob.notify_owner_when_overdue,
        "watched_sender": ob.watched_sender,
        "state": ob.state,
        "terms": [terms_json(t) for t in ob.terms.order_by("effective_from", "created_at")],
        "has_subscription": hasattr(ob, "subscription"),
    }

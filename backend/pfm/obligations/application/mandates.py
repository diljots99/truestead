"""Auto-debit mandates: information only, no bank connection (FR-025, FR-029)."""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from django.db import transaction

from pfm.accounts.application import obligation_port
from pfm.audit.application.services import AuditActor
from pfm.common import fieldcrypt
from pfm.common.clock import household_today
from pfm.common.problems import NotVisible, Problem
from pfm.identity.application.membership import Actor
from pfm.obligations.application import audit_events as ae
from pfm.obligations.application import read_model, visibility
from pfm.obligations.application.dto import PAYMENT_METHODS
from pfm.obligations.application.parse import date_of, money_of, uuid_of
from pfm.obligations.domain import bill, schedule
from pfm.obligations.infrastructure.models import Mandate, Obligation

TYPES = tuple(m for m in PAYMENT_METHODS if m != "manual")


def mandate_json(m: Mandate) -> dict[str, Any]:
    reference = fieldcrypt.unseal("mandate", bytes(m.reference_enc)) if m.reference_enc else None
    return {
        "id": str(m.id),
        "type": m.type,
        "payee_label": m.payee_label,
        "paying_account_id": str(m.paying_account_id),
        "max_amount": read_model.money_json(m.max_amount),
        "frequency": m.frequency,
        "state": m.state,
        "ended_on": read_model.iso(m.ended_on),
        "reference_masked": bill.mask_number(reference) if reference else None,
    }


def _apply(actor: Actor, m: Mandate, d: dict[str, Any]) -> None:
    if "type" in d:
        if d["type"] not in TYPES:
            raise Problem(
                "Choose NACH, UPI AutoPay or card standing instruction.",
                code="invalid_mandate_type",
            )
        m.type = d["type"]
    if "frequency" in d:
        if d["frequency"] not in schedule.KINDS:
            raise Problem("Choose how often it is debited.", code="invalid_schedule")
        m.frequency = d["frequency"]
    if "paying_account_id" in d:
        account = uuid_of(d["paying_account_id"], "paying_account_id")
        if (
            account is None
            or not obligation_port.exists(account)
            or not (actor.is_owner or account in obligation_port.visible_ids(actor))
        ):
            raise Problem("Choose an account you can see.", code="invalid_account")
        m.paying_account_id = account
    if "max_amount" in d:
        amount, _ = money_of(d["max_amount"], "max_amount")
        if amount is not None and amount < 0:
            raise Problem("The limit cannot be negative.", code="invalid_amount")
        m.max_amount = amount
    if "payee_label" in d:
        m.payee_label = d["payee_label"]
    if d.get("reference"):
        m.reference_enc = fieldcrypt.seal("mandate", str(d["reference"]))
    if "ended_on" in d:
        m.ended_on = date_of(d["ended_on"], "ended_on")
        if m.ended_on is not None:
            m.state = "ended"


@transaction.atomic
def create(actor: Actor, audit: AuditActor, ob: Obligation, d: dict[str, Any]) -> Mandate:
    m = Mandate(obligation=ob, started_on=household_today(), payee_label=ob.payee_label)
    for required in ("type", "paying_account_id", "frequency"):
        if required not in d:
            raise Problem(
                "Fill in the mandate type, account and frequency.", code="validation_error"
            )
    _apply(actor, m, d)
    m.save()
    ae.audit(ae.MANDATE_CHANGED, "mandate", m.id, None, {"type": m.type, "state": m.state}, audit)
    return m


@transaction.atomic
def update(actor: Actor, audit: AuditActor, mandate_id: uuid.UUID, d: dict[str, Any]) -> Mandate:
    m = Mandate.objects.filter(id=mandate_id).first()
    if m is None or not visibility.can_see(actor, m.obligation_id):
        raise NotVisible("No such mandate.")
    before = {"type": m.type, "state": m.state}
    _apply(actor, m, d)
    m.save()
    ae.audit(ae.MANDATE_CHANGED, "mandate", m.id, before, {"type": m.type, "state": m.state}, audit)
    return m  # type: ignore[no-any-return]


def for_obligation(actor: Actor, obligation_id: uuid.UUID) -> list[Mandate]:
    visibility.get_obligation(actor, obligation_id)
    return list(Mandate.objects.filter(obligation_id=obligation_id).order_by("started_on"))


def active_max(obligation_id: uuid.UUID, today: dt.date) -> Any:
    row = (
        Mandate.objects.filter(obligation_id=obligation_id, state="active")
        .exclude(max_amount=None)
        .first()
    )
    return row.max_amount if row else None

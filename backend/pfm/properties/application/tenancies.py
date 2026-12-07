# mypy: disable-error-code="no-any-return"
"""Tenancies, terms and the rent schedule (US2: T055 to T060)."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from django.db import IntegrityError, transaction

from pfm.properties.application.audit import AuditActor, audit
from pfm.properties.application.errors import Conflict, Invalid, NotFound
from pfm.properties.application.properties import get_unit
from pfm.properties.domain import schedule
from pfm.properties.infrastructure import crypto
from pfm.properties.infrastructure import models as m

HORIZON_MONTHS = 12


@dataclass(frozen=True)
class PartyInput:
    person_id: uuid.UUID
    display_name: str
    phone: str | None = None
    pan: str | None = None
    id_number: str | None = None
    email: str | None = None
    vpas: tuple[str, ...] = ()


@dataclass(frozen=True)
class TermInput:
    effective_from: dt.date
    base_rent: Decimal
    due_day: int
    escalation_kind: str = "none"
    escalation_value: Decimal | None = None
    escalation_interval_months: int | None = None
    escalation_anchor: dt.date | None = None
    rent_grace_days: int | None = None
    reason: str = ""


@dataclass(frozen=True)
class TenancyInput:
    unit_id: uuid.UUID
    party: PartyInput
    start_date: dt.date
    end_date: dt.date | None
    collection_account_id: uuid.UUID
    collecting_person_id: uuid.UUID
    term: TermInput
    deposit_amount: Decimal = Decimal("0")
    co_tenant_names: list[str] = field(default_factory=list)
    inclusions: list[str] = field(default_factory=list)
    lock_in_months: int = 0
    notice_days: int = 0
    shared: bool = False


def get_tenancy(tenancy_id: uuid.UUID) -> m.Tenancy:
    try:
        return m.Tenancy.objects.get(id=tenancy_id)
    except m.Tenancy.DoesNotExist as exc:
        raise NotFound("That tenancy does not exist.") from exc


def _to_term(row: m.TenancyTerm) -> schedule.Term:
    return schedule.Term(
        effective_from=row.effective_from,
        base_rent=row.base_rent,
        due_day=row.due_day,
        escalation_kind=row.escalation_kind,
        escalation_value=row.escalation_value,
        escalation_interval_months=row.escalation_interval_months,
        escalation_anchor=row.escalation_anchor,
    )


def terms_of(tenancy: m.Tenancy) -> list[schedule.Term]:
    return [_to_term(r) for r in m.TenancyTerm.objects.filter(tenancy=tenancy)]


def _validate_term(t: TermInput) -> schedule.Term:
    term = schedule.Term(
        t.effective_from,
        t.base_rent,
        t.due_day,
        t.escalation_kind,
        t.escalation_value,
        t.escalation_interval_months,
        t.escalation_anchor,
    )
    try:
        schedule.validate_term(term)
    except schedule.ScheduleError as exc:
        raise Invalid(str(exc)) from exc
    return term


def _seal(tenant_id: uuid.UUID, party: m.TenantParty, p: PartyInput) -> None:
    for attr, value in (("phone", p.phone), ("pan", p.pan), ("id_number", p.id_number)):
        if value:
            sealed = crypto.seal(tenant_id, value)
            setattr(party, f"{attr}_ciphertext", sealed.ciphertext)
            setattr(party, f"{attr}_last4", sealed.last4)
    if p.email:
        party.email_ciphertext = crypto.encrypt(tenant_id, p.email)


def extend_schedule(tenancy: m.Tenancy, today: dt.date) -> int:
    """Create missing rent rows up to HORIZON_MONTHS ahead (also run nightly). Idempotent."""
    through = schedule.add_months(today, HORIZON_MONTHS)
    end = tenancy.moved_out_on or tenancy.end_date
    rows = schedule.build_schedule(tenancy.start_date, end, terms_of(tenancy), through)
    have = set(m.RentDue.objects.filter(tenancy=tenancy).values_list("period", flat=True))
    new = [
        m.RentDue(
            tenancy=tenancy,
            period=r.period,
            due_date=r.due_date,
            amount=r.amount,
            basis=r.basis,
            tenant_id=tenancy.tenant_id,
        )
        for r in rows
        if r.period not in have
    ]
    m.RentDue.objects.bulk_create(new)
    return len(new)


@transaction.atomic
def create_tenancy(actor: AuditActor, data: TenancyInput, today: dt.date) -> m.Tenancy:
    unit = get_unit(data.unit_id)
    if data.end_date and data.end_date < data.start_date:
        raise Invalid("The end date cannot be before the start date.")
    if data.deposit_amount < 0:
        raise Invalid("The deposit cannot be negative.")
    _validate_term(data.term)
    if not data.shared:
        _refuse_overlap(unit, data.start_date, data.end_date)
    tenant_id = unit.tenant_id
    party = m.TenantParty(
        person_id=data.party.person_id,
        display_name=data.party.display_name,
        created_by=str(actor.actor_id),
    )
    _seal(tenant_id, party, data.party)
    try:
        with transaction.atomic():
            party.save()
            for vpa in data.party.vpas:
                sealed = crypto.seal(tenant_id, vpa)
                m.TenantVpa.objects.create(
                    party=party,
                    upi_vpa_ciphertext=sealed.ciphertext,
                    upi_vpa_last4=sealed.last4,
                    upi_vpa_blind=sealed.blind,
                )
            tenancy = m.Tenancy.objects.create(
                unit=unit,
                primary_tenant=party,
                co_tenant_names=data.co_tenant_names,
                start_date=data.start_date,
                end_date=data.end_date,
                collection_account_id=data.collection_account_id,
                collecting_person_id=data.collecting_person_id,
                inclusions=data.inclusions,
                lock_in_months=data.lock_in_months,
                notice_days=data.notice_days,
                deposit_amount=data.deposit_amount,
                status="upcoming" if data.start_date > today else "active",
                shared=data.shared,
                created_by=str(actor.actor_id),
            )
    except IntegrityError as exc:
        raise Conflict(
            "This unit already has a tenancy in those dates; mark it shared to allow it."
        ) from exc
    _add_term(actor, tenancy, data.term)
    extend_schedule(tenancy, today)
    audit(actor, "tenancy.create", "tenancy", tenancy.id, None, {"unit_id": str(unit.id)})
    return tenancy


def _refuse_overlap(unit: m.Unit, start: dt.date, end: dt.date | None) -> None:
    """Same rule as the database exclusion constraint, so it also holds where the extension is
    missing (the constraint stays as the backstop against races)."""
    far = dt.date.max
    for other in m.Tenancy.objects.filter(unit=unit, shared=False):
        theirs_end = other.moved_out_on or other.end_date or far
        if start <= theirs_end and (end or far) >= other.start_date:
            raise Conflict(
                "This unit already has a tenancy in those dates; mark it shared to allow it."
            )


def _add_term(actor: AuditActor, tenancy: m.Tenancy, t: TermInput) -> m.TenancyTerm:
    return m.TenancyTerm.objects.create(
        tenancy=tenancy,
        effective_from=t.effective_from,
        base_rent=t.base_rent,
        due_day=t.due_day,
        escalation_kind=t.escalation_kind,
        escalation_value=t.escalation_value,
        escalation_interval_months=t.escalation_interval_months,
        escalation_anchor=t.escalation_anchor,
        rent_grace_days=t.rent_grace_days,
        reason=t.reason,
        created_by=str(actor.actor_id),
    )


@transaction.atomic
def change_terms(
    actor: AuditActor, tenancy: m.Tenancy, t: TermInput, today: dt.date
) -> m.TenancyTerm:
    """New effective-dated version; rows already received are not rewritten."""
    if tenancy.status == "closed":
        raise Conflict("A closed tenancy cannot change terms.")
    _validate_term(t)
    if m.TenancyTerm.objects.filter(tenancy=tenancy, effective_from=t.effective_from).exists():
        raise Conflict("Terms already start on that date.")
    term = _add_term(actor, tenancy, t)
    paid = set(
        m.PaymentAllocation.objects.filter(tenancy=tenancy, item_type="rent_due").values_list(
            "item_id", flat=True
        )
    )
    first = dt.date(t.effective_from.year, t.effective_from.month, 1)
    m.RentDue.objects.filter(tenancy=tenancy, period__gte=first).exclude(id__in=paid).exclude(
        basis="adjusted"
    ).delete()
    extend_schedule(tenancy, today)
    audit(
        actor,
        "tenancy.terms",
        "tenancy_term",
        term.id,
        None,
        {"effective_from": str(t.effective_from)},
    )
    return term


@transaction.atomic
def give_notice(actor: AuditActor, tenancy: m.Tenancy, on: dt.date) -> m.Tenancy:
    if tenancy.status not in ("active", "upcoming"):
        raise Conflict("Notice can be recorded only on a live tenancy.")
    tenancy.status = "notice"
    tenancy.notice_given_on = on
    tenancy.save()
    audit(actor, "tenancy.notice", "tenancy", tenancy.id, None, {"on": str(on)})
    return tenancy


def masked_party(party: m.TenantParty) -> dict[str, str | None]:
    return {
        "name": party.display_name,
        "phone": crypto.mask(party.phone_last4),
        "pan": crypto.mask(party.pan_last4),
        "id_number": crypto.mask(party.id_number_last4),
    }

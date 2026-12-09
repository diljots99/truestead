# mypy: disable-error-code="no-any-return"
"""Meters, readings and utility billing runs (US10 part 1: T105 to T107).

Readings are append-only: a correction supersedes, never edits. A reading lower than the last is
refused unless a meter change is recorded.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

from django.db import transaction

from pfm.properties.application.audit import AuditActor, audit
from pfm.properties.application.errors import Conflict, Invalid, NotFound
from pfm.properties.domain import utility as rules
from pfm.properties.domain.money import rate4
from pfm.properties.infrastructure import crypto
from pfm.properties.infrastructure import models as m

UTILITIES = {"electricity", "water", "gas", "other"}


def get_meter(meter_id: uuid.UUID) -> m.Meter:
    try:
        return m.Meter.objects.get(id=meter_id)
    except m.Meter.DoesNotExist as exc:
        raise NotFound("That meter does not exist.") from exc


def _recorder(actor: AuditActor) -> uuid.UUID:
    try:
        return uuid.UUID(str(actor.actor_id))
    except ValueError:
        return uuid.uuid4()


@transaction.atomic
def add_meter(
    actor: AuditActor,
    prop: m.ManagedProperty,
    kind: str,
    utility: str,
    unit_id: uuid.UUID | None = None,
    identifier: str | None = None,
    allocation: dict[str, Any] | None = None,
    details: dict[str, Any] | None = None,
) -> m.Meter:
    if kind not in ("main", "sub") or utility not in UTILITIES:
        raise Invalid("Choose a meter kind and a utility from the list.")
    if kind == "sub" and unit_id is None:
        raise Invalid("A sub-meter belongs to a unit.")
    if unit_id is not None and not m.Unit.objects.filter(id=unit_id, property=prop).exists():
        raise NotFound("That unit is not in this property.")
    meter = m.Meter(
        property=prop, kind=kind, utility=utility, unit_id=unit_id, allocation=allocation,
        created_by=str(actor.actor_id),
    )  # fmt: skip
    if identifier:
        sealed = crypto.seal(prop.tenant_id, identifier)
        meter.identifier_ciphertext = sealed.ciphertext
        meter.identifier_last4 = sealed.last4
    if details:
        _apply_details(prop, meter, details)
    meter.save()
    audit(actor, "meter.add", "meter", meter.id, None, {"utility": utility})
    return meter


DETAIL_TEXT = {
    "provider": 80,
    "office": 160,
    "name_on_bill": 120,
    "tariff_category": 60,
}
DETAIL_FIELDS = {*DETAIL_TEXT, "sanctioned_load_kw", "connected_on", "meter_number",
                 "previous_identifier", "note"}  # fmt: skip


def _apply_details(prop: m.ManagedProperty, meter: m.Meter, details: dict[str, Any]) -> None:
    """Set the connection details that are present; an empty value clears one."""
    for name, limit in DETAIL_TEXT.items():
        if name in details:
            text = str(details[name] or "").strip()
            if len(text) > limit:
                raise Invalid(f"{name.replace('_', ' ').capitalize()} is too long.")
            setattr(meter, name, text or None)
    if "note" in details:
        meter.note = str(details["note"] or "").strip()
    if "sanctioned_load_kw" in details:
        raw = details["sanctioned_load_kw"]
        try:
            load = None if raw in (None, "") else Decimal(str(raw))
            if load is not None and (not load.is_finite() or load <= 0 or load >= 100000):
                raise ArithmeticError
        except ArithmeticError as exc:
            raise Invalid("The sanctioned load must be a number of kilowatts above zero.") from exc
        meter.sanctioned_load_kw = None if load is None else load.quantize(Decimal("0.001"))
    if "connected_on" in details:
        raw = details["connected_on"]
        try:
            meter.connected_on = None if raw in (None, "") else dt.date.fromisoformat(str(raw))
        except ValueError as exc:
            raise Invalid("The connection date must look like 2026-12-01.") from exc
    for name in ("meter_number", "previous_identifier"):
        if name in details:
            text = str(details[name] or "").strip()
            sealed = crypto.seal(prop.tenant_id, text) if text else None
            setattr(meter, f"{name}_ciphertext", sealed.ciphertext if sealed else None)
            setattr(meter, f"{name}_last4", sealed.last4 if sealed else None)


@transaction.atomic
def update_meter(
    actor: AuditActor, meter: m.Meter, details: dict[str, Any], active: bool | None = None
) -> m.Meter:
    _apply_details(meter.property, meter, details)
    if active is not None:
        meter.active = active
    meter.save()
    audit(actor, "meter.update", "meter", meter.id, None, {"fields": sorted(details)})
    return meter


def live_readings(meter: m.Meter) -> list[m.MeterReading]:
    rows = list(m.MeterReading.objects.filter(meter=meter).order_by("reading_date", "created_at"))
    superseded = {r.supersedes_id for r in rows if r.supersedes_id}
    return [r for r in rows if r.id not in superseded]


@transaction.atomic
def record_reading(
    actor: AuditActor,
    meter: m.Meter,
    on: dt.date,
    value: Decimal,
    photo_document_id: uuid.UUID | None = None,
    supersedes_id: uuid.UUID | None = None,
) -> m.MeterReading:
    if value < 0:
        raise Invalid("A reading cannot be negative.")
    live = live_readings(meter)
    if supersedes_id is not None:
        if supersedes_id not in {r.id for r in live}:
            raise NotFound("That reading cannot be corrected.")
        live = [r for r in live if r.id != supersedes_id]
    if live and value < live[-1].value:
        raise Invalid("The new reading is lower than the last one; record a meter change.")
    reading = m.MeterReading.objects.create(
        meter=meter, reading_date=on, value=value, photo_document_id=photo_document_id,
        recorded_by=_recorder(actor), supersedes_id=supersedes_id, created_by=str(actor.actor_id),
    )  # fmt: skip
    audit(actor, "meter.reading", "meter_reading", reading.id, None, {"value": str(value)})
    return reading


@transaction.atomic
def record_change(
    actor: AuditActor, meter: m.Meter, on: dt.date, closing: Decimal, opening: Decimal
) -> m.MeterChange:
    live = live_readings(meter)
    if live and closing < live[-1].value:
        raise Invalid("The closing reading of the old meter is lower than its last reading.")
    if opening < 0:
        raise Invalid("A reading cannot be negative.")
    who = str(actor.actor_id)
    m.MeterReading.objects.create(
        meter=meter, reading_date=on, value=closing, recorded_by=_recorder(actor), created_by=who
    )
    m.MeterReading.objects.create(
        meter=meter, reading_date=on, value=opening, opening=True,
        recorded_by=_recorder(actor), created_by=who,
    )  # fmt: skip
    change = m.MeterChange.objects.create(
        meter=meter, changed_on=on, closing_reading=closing, opening_reading=opening, created_by=who
    )
    audit(actor, "meter.change", "meter_change", change.id, None, {"on": str(on)})
    return change


def units_between(
    meter: m.Meter, start: dt.date, end: dt.date
) -> tuple[Decimal, Decimal, Decimal] | None:
    """(baseline, last, units) for readings up to `end`; None when there is nothing to bill."""
    rows = [r for r in live_readings(meter) if r.reading_date <= end]
    baseline_rows = [r for r in rows if r.reading_date < start]
    inside = [r for r in rows if r.reading_date >= start]
    if not inside or not baseline_rows:
        return None
    prev = baseline_rows[-1]
    total = Decimal(0)
    for r in inside:
        if not r.opening:
            total += r.value - prev.value
        prev = r
    return baseline_rows[-1].value, inside[-1].value, total


@transaction.atomic
def run_billing(
    actor: AuditActor,
    prop: m.ManagedProperty,
    utility: str,
    start: dt.date,
    end: dt.date,
    flat_rate: Decimal | None = None,
    main_bill_total: Decimal | None = None,
    owner_borne_fixed: Decimal = Decimal(0),
    dry_run: bool = False,
) -> m.UtilityBillingRun:
    """Each unit's charge: units x rate to the paisa; the rate and its source are kept."""
    if end < start:
        raise Invalid("The period end is before its start.")
    mains = list(m.Meter.objects.filter(property=prop, utility=utility, kind="main", active=True))
    try:
        if flat_rate is not None:
            rate, source = rate4(flat_rate), "flat"
        else:
            if main_bill_total is None or not mains:
                raise Invalid("Give a flat rate, or the main bill total and a main meter.")
            main_units = Decimal(0)
            for x in mains:
                span = units_between(x, start, end)
                main_units += span[2] if span else Decimal(0)
            rate = rules.derive_rate(main_bill_total, owner_borne_fixed, main_units)
            source = "main_bill"
        lines: list[dict[str, str]] = []
        for meter in m.Meter.objects.filter(
            property=prop, utility=utility, kind="sub", active=True
        ):
            span = units_between(meter, start, end)
            if span is None:
                lines.append(
                    {
                        "unit_id": str(meter.unit_id),
                        "meter_id": str(meter.id),
                        "status": "no_reading",
                    }
                )
                continue
            line = rules.bill_utility(Decimal(0), span[2], rate)
            lines.append(
                {
                    "unit_id": str(meter.unit_id), "meter_id": str(meter.id), "status": "billed",
                    "opening": str(span[0]), "closing": str(span[1]), "units": str(line.units),
                    "rate": str(rate), "amount": str(line.amount),
                }
            )  # fmt: skip
    except rules.UtilityError as exc:
        raise Invalid(str(exc)) from exc
    run = m.UtilityBillingRun(
        property=prop, utility=utility, period_start=start, period_end=end, rate=rate,
        rate_source=source, lines=lines, tenant_id=prop.tenant_id, created_by=str(actor.actor_id),
    )  # fmt: skip
    if dry_run:
        return run
    if m.UtilityBillingRun.objects.filter(
        property=prop, utility=utility, period_start=start, period_end=end
    ).exists():
        raise Conflict("This period has already been billed.")
    run.save()
    audit(actor, "utility.bill", "utility_billing_run", run.id, None, {"period": f"{start}..{end}"})
    return run

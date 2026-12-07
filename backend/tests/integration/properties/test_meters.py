from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal as D

import pytest

from pfm.audit.application.services import AuditActor
from pfm.properties.application import meters
from pfm.properties.application.errors import Conflict, Invalid, NotFound
from pfm.properties.infrastructure import models as m

pytestmark = pytest.mark.django_db
NOV = (dt.date(2026, 11, 1), dt.date(2026, 11, 30))


def sub(actor: AuditActor, prop: m.ManagedProperty, unit: m.Unit) -> m.Meter:
    return meters.add_meter(actor, prop, "sub", "electricity", unit.id, identifier="EB123456")


def test_sc009_units_and_rate(actor: AuditActor, prop: m.ManagedProperty, unit: m.Unit) -> None:
    meter = sub(actor, prop, unit)
    assert meter.identifier_last4 == "3456" and meters.get_meter(meter.id) == meter
    meters.record_reading(actor, meter, dt.date(2026, 10, 31), D("4210"))
    meters.record_reading(actor, meter, dt.date(2026, 11, 30), D("4390"))
    dry = meters.run_billing(actor, prop, "electricity", *NOV, flat_rate=D("8"), dry_run=True)
    assert dry.lines[0]["units"] == "180.0000" and dry.lines[0]["amount"] == "1440.00"
    assert m.UtilityBillingRun.objects.count() == 0
    run = meters.run_billing(actor, prop, "electricity", *NOV, flat_rate=D("8"))
    assert run.rate_source == "flat" and m.UtilityBillingRun.objects.count() == 1
    with pytest.raises(Conflict):
        meters.run_billing(actor, prop, "electricity", *NOV, flat_rate=D("8"))


def test_rate_from_main_bill(actor: AuditActor, prop: m.ManagedProperty, unit: m.Unit) -> None:
    main = meters.add_meter(actor, prop, "main", "electricity")
    meter = sub(actor, prop, unit)
    for mt, a, b in ((main, "0", "1200"), (meter, "0", "180")):
        meters.record_reading(actor, mt, dt.date(2026, 10, 31), D(a))
        meters.record_reading(actor, mt, dt.date(2026, 11, 30), D(b))
    run = meters.run_billing(
        actor, prop, "electricity", *NOV, main_bill_total=D("10000"), owner_borne_fixed=D("1000")
    )
    assert run.rate == D("7.5") and run.rate_source == "main_bill"
    assert run.lines[0]["amount"] == "1350.00"
    with pytest.raises(Invalid):
        meters.run_billing(actor, prop, "water", *NOV, main_bill_total=D("1"))
    with pytest.raises(Invalid):
        meters.run_billing(actor, prop, "electricity", NOV[1], NOV[0], flat_rate=D("1"))
    later = (dt.date(2027, 1, 1), dt.date(2027, 1, 31))
    with pytest.raises(Invalid):
        meters.run_billing(actor, prop, "electricity", *later, main_bill_total=D("1"))


def test_no_reading_line(actor: AuditActor, prop: m.ManagedProperty, unit: m.Unit) -> None:
    sub(actor, prop, unit)
    run = meters.run_billing(actor, prop, "electricity", *NOV, flat_rate=D("8"))
    assert run.lines[0]["status"] == "no_reading"


def test_lower_reading_change_and_supersede(
    actor: AuditActor, prop: m.ManagedProperty, unit: m.Unit
) -> None:
    meter = sub(actor, prop, unit)
    first = meters.record_reading(actor, meter, dt.date(2026, 10, 31), D("100"))
    with pytest.raises(Invalid):
        meters.record_reading(actor, meter, dt.date(2026, 11, 15), D("50"))
    with pytest.raises(Invalid):
        meters.record_reading(actor, meter, dt.date(2026, 11, 15), D("-1"))
    meters.record_reading(actor, meter, dt.date(2026, 10, 31), D("90"), supersedes_id=first.id)
    assert [r.value for r in meters.live_readings(meter)] == [D("90")]
    with pytest.raises(NotFound):
        meters.record_reading(actor, meter, NOV[0], D("95"), supersedes_id=uuid.uuid4())
    with pytest.raises(Invalid):
        meters.record_change(actor, meter, dt.date(2026, 11, 10), D("80"), D("0"))
    with pytest.raises(Invalid):
        meters.record_change(actor, meter, dt.date(2026, 11, 10), D("120"), D("-1"))
    meters.record_change(actor, meter, dt.date(2026, 11, 10), D("120"), D("0"))
    meters.record_reading(actor, meter, NOV[1], D("30"))
    run = meters.run_billing(actor, prop, "electricity", *NOV, flat_rate=D("2"))
    assert run.lines[0]["units"] == "60.0000"  # 90 -> 120, then 0 -> 30


def test_add_meter_validation(actor: AuditActor, prop: m.ManagedProperty) -> None:
    for kw in (
        {"kind": "x", "utility": "water"},
        {"kind": "sub", "utility": "water"},
        {"kind": "sub", "utility": "water", "unit_id": uuid.uuid4()},
    ):
        with pytest.raises((Invalid, NotFound)):
            meters.add_meter(actor, prop, **kw)  # type: ignore[arg-type]
    with pytest.raises(NotFound):
        meters.get_meter(uuid.uuid4())

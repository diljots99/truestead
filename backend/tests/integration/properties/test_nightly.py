from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal as D
from typing import Any

import pytest

from pfm.audit.application.services import AuditActor
from pfm.properties.application import matching, nightly, rent, tenancies
from pfm.properties.infrastructure import models as m
from pfm.properties.infrastructure import tasks
from tests.fakes.properties_ports import Fakes
from tests.integration.properties.conftest import TODAY, tenancy_input

pytestmark = pytest.mark.django_db
ACCOUNT = uuid.UUID(int=77)


def test_schedule_start_and_idempotence(actor: AuditActor, unit: m.Unit, fakes: Fakes) -> None:
    t = tenancies.create_tenancy(actor, tenancy_input(unit), TODAY)  # starts 1 Dec
    later = TODAY + dt.timedelta(days=40)
    first = nightly.run(later, actor)
    assert first.started == 1 and first.rows_added >= 1
    t.refresh_from_db()
    assert t.status == "active"
    second = nightly.run(later, actor)
    assert second.rows_added == 0 and second.started == 0


def test_advance_release(actor: AuditActor, unit: m.Unit, fakes: Fakes) -> None:
    term = tenancies.TermInput(dt.date(2026, 11, 1), D("25000"), 5)
    t = tenancies.create_tenancy(
        actor, tenancy_input(unit, start_date=dt.date(2026, 11, 1), term=term), TODAY
    )
    total = sum((r.amount for r in m.RentDue.objects.filter(tenancy=t)), D(0))
    entry = fakes.add_credit(ACCOUNT, str(total + D("25000")), dt.date(2026, 11, 6))
    matching.match_credit(actor, t.id, entry, "owner", TODAY)
    assert rent.advance_held(t) == D("25000")
    assert nightly.release_advance(actor, t, TODAY) == D("0.00")  # nothing new has fallen due yet
    later = dt.date(2027, 12, 6)
    nightly.run(later, actor)
    assert rent.advance_held(t) == D("0.00")
    assert fakes.releases and fakes.releases[0][1] == D("25000")
    assert nightly.release_advance(actor, t, later) == D("0.00")
    only_row = [d for d in rent.dues(t, later) if d.period == dt.date(2027, 12, 1)]
    assert only_row[0].status == "received"


def test_task_wrappers(household: Any, actor: AuditActor, unit: m.Unit, fakes: Fakes) -> None:
    tenancies.create_tenancy(actor, tenancy_input(unit), TODAY)
    n = tasks.nightly_for(str(household["tenant"].id))
    assert n >= 0
    assert tasks.nightly_all() >= 0

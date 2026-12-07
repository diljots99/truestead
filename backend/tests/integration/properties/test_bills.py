from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal as D

import pytest

from pfm.audit.application.services import AuditActor
from pfm.properties.application import bills, tenancies
from pfm.properties.application.errors import Conflict, Invalid, NotFound
from pfm.properties.domain.late_fee import LateFeeRule
from pfm.properties.infrastructure import models as m
from tests.integration.properties.conftest import TODAY, tenancy_input

pytestmark = pytest.mark.django_db
OCT = dt.date(2026, 10, 1)


@pytest.fixture
def live(actor: AuditActor, unit: m.Unit) -> m.Tenancy:
    term = tenancies.TermInput(dt.date(2026, 10, 1), D("25000"), 5)
    return tenancies.create_tenancy(
        actor, tenancy_input(unit, start_date=dt.date(2026, 10, 1), term=term), TODAY
    )


def test_issue_gap_free_numbers_and_immutable_lines(actor: AuditActor, live: m.Tenancy) -> None:
    b = bills.draft_bill(actor, live, OCT)
    bills.add_line(actor, b, "utility", D("1440.00"), "Electricity", "180 units x 8.0000")
    issued = bills.issue(actor, b, TODAY)
    assert issued.number == 1 and issued.total == D("26440.00")
    assert bills.get_bill(b.id) == b and len(bills.lines_of(b)) == 2
    with pytest.raises(Conflict):
        bills.add_line(actor, issued, "other", D("1"), "late")
    with pytest.raises(Conflict):
        bills.issue(actor, issued, TODAY)
    with pytest.raises(Conflict):
        bills.draft_bill(actor, live, OCT)
    second = bills.issue(actor, bills.draft_bill(actor, live, dt.date(2026, 11, 15)), TODAY)
    assert second.number == 2


def test_void_then_redraft(actor: AuditActor, live: m.Tenancy) -> None:
    b = bills.issue(actor, bills.draft_bill(actor, live, OCT), TODAY)
    with pytest.raises(Invalid):
        bills.void(actor, b, " ")
    bills.void(actor, b, "wrong period")
    with pytest.raises(Conflict):
        bills.void(actor, b, "again")
    assert bills.draft_bill(actor, live, OCT).status == "draft"
    with pytest.raises(NotFound):
        bills.get_bill(uuid.uuid4())


def test_empty_bill_and_bad_line(actor: AuditActor, live: m.Tenancy) -> None:
    b = bills.draft_bill(actor, live, dt.date(2020, 1, 1))  # no rent row that month
    with pytest.raises(Invalid):
        bills.issue(actor, b, TODAY)
    with pytest.raises(Invalid):
        bills.add_line(actor, b, "nope", D("1"), "x")
    live.status = "closed"
    with pytest.raises(Conflict):
        bills.draft_bill(actor, live, OCT)


def test_late_fee_lines_idempotent_and_waivable(actor: AuditActor, live: m.Tenancy) -> None:
    rule = LateFeeRule(("rent",), 5, "fixed", D("500"), dt.date(2026, 1, 1))
    b = bills.draft_bill(actor, live, dt.date(2026, 11, 1))
    added = bills.add_late_fee_lines(actor, b, TODAY, rule)
    assert added == 2  # Oct and Nov rent unpaid
    assert bills.add_late_fee_lines(actor, b, TODAY, rule) == 0
    fee = m.TenantBillLine.objects.filter(bill=b, kind="late_fee").first()
    assert fee is not None
    bills.waive_late_fee(actor, fee, "first time")
    assert fee.amount == D("0.00")
    with pytest.raises(Invalid):
        bills.waive_late_fee(actor, fee, " ")
    rent_line = m.TenantBillLine.objects.filter(bill=b, kind="rent").first()
    assert rent_line is not None
    with pytest.raises(Invalid):
        bills.waive_late_fee(actor, rent_line, "x")
    bills.issue(actor, b, TODAY)
    with pytest.raises(Conflict):
        bills.waive_late_fee(actor, fee, "late")


def test_no_fee_inside_grace(actor: AuditActor, live: m.Tenancy) -> None:
    rule = LateFeeRule(("rent",), 1000, "fixed", D("500"), dt.date(2026, 1, 1))
    b = bills.draft_bill(actor, live, dt.date(2026, 11, 1))
    assert bills.add_late_fee_lines(actor, b, TODAY, rule) == 0

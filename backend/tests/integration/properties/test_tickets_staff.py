from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal as D

import pytest

from pfm.audit.application.services import AuditActor
from pfm.properties.application import bills, properties, staff, tenancies, tickets
from pfm.properties.application.errors import Conflict, Invalid, NotFound
from pfm.properties.infrastructure import models as m
from tests.integration.properties.conftest import TODAY, tenancy_input

pytestmark = pytest.mark.django_db


def test_ticket_lifecycle_and_invoice_difference(
    actor: AuditActor, prop: m.ManagedProperty, household: dict
) -> None:
    t = tickets.open_ticket(actor, prop, "Leaking tap", TODAY, "high")
    assert tickets.get_ticket(t.id) == t
    v = staff.add_vendor(actor, prop.tenant_id, "Plumb Co", ["plumbing"], contact="9811122233")
    assert v.contact_last4 == "2233"
    q = tickets.add_quote(actor, t, v, D("2400"))
    with pytest.raises(Invalid):
        tickets.add_quote(actor, t, v, D("0"))
    tickets.approve_quote(actor, t, q, uuid.uuid4(), TODAY)
    assert t.status == "approved" and t.vendor == v
    with pytest.raises(NotFound):
        tickets.approve_quote(actor, t, m.TicketQuote(ticket_id=uuid.uuid4()), uuid.uuid4(), TODAY)
    tickets.transition(actor, t, "in_progress", TODAY)
    with pytest.raises(Invalid):
        tickets.transition(actor, t, "done", TODAY)
    inv = tickets.add_invoice(actor, t, D("2400"), payment_amount=D("2300"))
    assert inv.matched_difference == D("100")
    assert tickets.add_invoice(actor, t, D("1")).matched_difference is None
    with pytest.raises(Invalid):
        tickets.add_invoice(actor, t, D("0"))
    tickets.transition(actor, t, "done", TODAY)
    with pytest.raises(Conflict):
        tickets.transition(actor, t, "open", TODAY)
    assert [h["status"] for h in t.history] == ["open", "approved", "in_progress", "done"]
    assert tickets.tenant_cost(t) == D("0.00")


def test_done_with_note_and_validation(actor: AuditActor, prop: m.ManagedProperty) -> None:
    t = tickets.open_ticket(actor, prop, "Paint", TODAY)
    for to in ("approved", "in_progress"):
        tickets.transition(actor, t, to, TODAY)
    tickets.transition(actor, t, "done", TODAY, note="done in-house")
    assert t.done_note == "done in-house"
    for kw in ({"issue": " "}, {"issue": "x", "priority": "p"}, {"issue": "x", "cost_bearer": "z"}):
        with pytest.raises(Invalid):
            tickets.open_ticket(actor, prop, reported_on=TODAY, **kw)  # type: ignore[arg-type]
    with pytest.raises(NotFound):
        tickets.get_ticket(uuid.uuid4())


def test_tenant_borne_cost_becomes_reimbursement(
    actor: AuditActor, prop: m.ManagedProperty, unit: m.Unit
) -> None:
    term = tenancies.TermInput(dt.date(2026, 10, 1), D("25000"), 5)
    ten = tenancies.create_tenancy(
        actor, tenancy_input(unit, start_date=dt.date(2026, 10, 1), term=term), TODAY
    )
    t = tickets.open_ticket(actor, prop, "Broken door by tenant", TODAY, cost_bearer="tenant")
    with pytest.raises(Invalid):
        tickets.bill_reimbursement(actor, t, bills.draft_bill(actor, ten, dt.date(2026, 10, 1)))
    tickets.add_invoice(actor, t, D("3000"))
    b = bills.draft_bill(actor, ten, dt.date(2026, 11, 1))
    line = tickets.bill_reimbursement(actor, t, b)
    assert line.amount == D("3000") and line.kind == "reimbursement"
    with pytest.raises(Conflict):
        tickets.bill_reimbursement(actor, t, b)


def test_staff_shares_payments_and_advances(
    actor: AuditActor, prop: m.ManagedProperty, asset_id: uuid.UUID, fakes: object
) -> None:
    other_asset = uuid.uuid4()
    fakes.assets[other_asset] = fakes.assets[asset_id]  # type: ignore[attr-defined]
    other = properties.enable_management(actor, other_asset, "let_out", uuid.uuid4())
    s = staff.add_staff(
        actor,
        prop.tenant_id,
        "Ram",
        "caretaker",
        D("12000"),
        pay_day=1,
        contact="9800011122",
        id_number="123456789012",
    )
    assert s.id_last4 == "9012" and s.contact_last4 == "1122"
    with pytest.raises(Invalid):
        staff.split_payment(s, D("100"), TODAY)
    for bad in ([], [(prop, D("60")), (other, D("30"))], [(prop, D("100")), (other, D("0"))]):
        with pytest.raises(Invalid):
            staff.assign(actor, s, bad, TODAY)  # type: ignore[arg-type]
    staff.assign(actor, s, [(prop, D("60")), (other, D("40"))], dt.date(2026, 1, 1))
    staff.assign(actor, s, [(prop, D("50")), (other, D("50"))], dt.date(2026, 11, 1))
    parts = staff.split_payment(s, D("12000.01"), TODAY)
    assert sum(parts.values()) == D("12000.01") and len(parts) == 2
    assert sum(staff.split_payment(s, D("100"), dt.date(2026, 6, 1)).values()) == D("100")
    adv = staff.give_advance(actor, s, D("5000"), TODAY, months=2)
    staff.recover(actor, adv, D("2500"), TODAY)
    assert staff.owed(adv) == D("2500")
    for amt in (D("0"), D("2600")):
        with pytest.raises(Invalid):
            staff.recover(actor, adv, amt, TODAY)
    staff.recover(actor, adv, D("2500"), TODAY)
    assert staff.owed(adv) == D("0")
    with pytest.raises(Invalid):
        staff.give_advance(actor, s, D("0"), TODAY)
    for kw in ({"name": " "}, {"pay_amount": D("-1")}, {"pay_frequency": "daily"}, {"pay_day": 31}):
        base = {"name": "A", "role": "r", "pay_amount": D("1")}
        base.update(kw)
        with pytest.raises(Invalid):
            staff.add_staff(actor, prop.tenant_id, **base)  # type: ignore[arg-type]
    with pytest.raises(Invalid):
        staff.add_vendor(actor, prop.tenant_id, " ", [])
    staff.end_staff(actor, s)
    with pytest.raises(NotFound):
        staff.end_staff(actor, s)


def test_optional_contacts_left_out(actor: AuditActor, prop: m.ManagedProperty) -> None:
    v = staff.add_vendor(actor, prop.tenant_id, "Plain", [])
    s = staff.add_staff(actor, prop.tenant_id, "Sita", "cook", D("1"))
    assert v.contact_last4 is None and s.id_last4 is None and s.contact_last4 is None

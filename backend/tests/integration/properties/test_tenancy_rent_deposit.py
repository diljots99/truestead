"""US2 to US4: tenancy and schedule, matching and arrears, deposit and move-out."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal as D
from typing import Any

import pytest
from django.db import connection

from pfm.audit.application.services import AuditActor
from pfm.properties.application import deposits, matching, rent, tenancies
from pfm.properties.application.errors import Conflict, Invalid, NotFound
from pfm.properties.infrastructure import crypto
from pfm.properties.infrastructure import models as m
from tests.integration.properties.conftest import TODAY, tenancy_input

pytestmark = pytest.mark.django_db
ACCOUNT = uuid.UUID(int=77)


def test_tenancy_schedule_and_masked_identifiers(tenancy: m.Tenancy) -> None:
    rows = list(m.RentDue.objects.filter(tenancy=tenancy).order_by("period"))
    assert rows[0].period == dt.date(2026, 12, 1) and rows[0].amount == D("25000")
    assert rows[0].due_date == dt.date(2026, 12, 5)
    assert len(rows) == 12 and rows[-1].period == dt.date(2027, 11, 1)
    assert tenancy.status == "upcoming"
    assert tenancies.get_tenancy(tenancy.id) == tenancy
    party = tenancy.primary_tenant
    masked = tenancies.masked_party(party)
    assert masked == {"name": "Asha Rao", "phone": "••••2345", "pan": "••••234F", "id_number": None}
    tid = tenancy.tenant_id
    assert crypto.decrypt(tid, bytes(party.phone_ciphertext)) == "9800012345"
    assert b"9800012345" not in bytes(party.phone_ciphertext)
    vpa = m.TenantVpa.objects.get(party=party)
    assert vpa.upi_vpa_blind == crypto.blind_index(tid, "ASHA@upi")


def test_extend_schedule_is_idempotent_and_escalates(tenancy: m.Tenancy) -> None:
    assert tenancies.extend_schedule(tenancy, TODAY) == 0
    assert tenancies.extend_schedule(tenancy, dt.date(2027, 12, 1)) == 13
    row = m.RentDue.objects.get(tenancy=tenancy, period=dt.date(2027, 12, 1))
    assert row.amount == D("26250") and row.basis == "escalated"
    with pytest.raises(NotFound):
        tenancies.get_tenancy(uuid.uuid4())


def test_overlap_refused_unless_shared(actor: AuditActor, unit: m.Unit, tenancy: m.Tenancy) -> None:
    with pytest.raises(Conflict):
        tenancies.create_tenancy(actor, tenancy_input(unit, start_date=dt.date(2027, 3, 1)), TODAY)
    ok = tenancies.create_tenancy(
        actor, tenancy_input(unit, start_date=dt.date(2027, 3, 1), shared=True), TODAY
    )
    assert ok.shared


def test_create_validation(actor: AuditActor, unit: m.Unit) -> None:
    with pytest.raises(Invalid):
        tenancies.create_tenancy(actor, tenancy_input(unit, end_date=dt.date(2026, 1, 1)), TODAY)
    with pytest.raises(Invalid):
        tenancies.create_tenancy(actor, tenancy_input(unit, deposit_amount=D("-1")), TODAY)
    bad = tenancies.TermInput(dt.date(2026, 12, 1), D("1"), 31)
    with pytest.raises(Invalid):
        tenancies.create_tenancy(actor, tenancy_input(unit, term=bad), TODAY)
    started = tenancies.create_tenancy(
        actor, tenancy_input(unit, start_date=dt.date(2026, 11, 1)), TODAY
    )
    assert started.status == "active"


def test_change_terms_keeps_received_rows(
    actor: AuditActor, tenancy: m.Tenancy, fakes: Any
) -> None:
    first = m.RentDue.objects.get(tenancy=tenancy, period=dt.date(2026, 12, 1))
    m.PaymentAllocation.objects.create(
        tenancy=tenancy, entry_id=uuid.uuid4(), item_type="rent_due", item_id=first.id,
        amount=D("25000"), matched_by="owner",
    )  # fmt: skip
    new = tenancies.TermInput(dt.date(2027, 2, 1), D("30000"), 10, reason="renewal")
    tenancies.change_terms(actor, tenancy, new, TODAY)
    feb = m.RentDue.objects.get(tenancy=tenancy, period=dt.date(2027, 2, 1))
    assert feb.amount == D("30000") and feb.due_date == dt.date(2027, 2, 10)
    assert m.RentDue.objects.get(id=first.id).amount == D("25000")
    with pytest.raises(Conflict):
        tenancies.change_terms(actor, tenancy, new, TODAY)
    with pytest.raises(Invalid):
        tenancies.change_terms(
            actor, tenancy, tenancies.TermInput(dt.date(2027, 3, 1), D("1"), 0), TODAY
        )
    tenancy.status = "closed"
    with pytest.raises(Conflict):
        tenancies.change_terms(
            actor, tenancy, tenancies.TermInput(dt.date(2027, 4, 1), D("1"), 5), TODAY
        )


def test_notice(actor: AuditActor, tenancy: m.Tenancy) -> None:
    tenancies.give_notice(actor, tenancy, TODAY)
    assert tenancy.status == "notice"
    with pytest.raises(Conflict):
        tenancies.give_notice(actor, tenancy, TODAY)


def make_active(actor: AuditActor, unit: m.Unit, start: dt.date = dt.date(2026, 9, 1)) -> m.Tenancy:
    term = tenancies.TermInput(start, D("25000"), 5)
    return tenancies.create_tenancy(actor, tenancy_input(unit, start_date=start, term=term), TODAY)


def test_sc001_three_months_status_and_arrears(actor: AuditActor, unit: m.Unit, fakes: Any) -> None:
    t = make_active(actor, unit, dt.date(2026, 9, 1))  # Sep, Oct, Nov due
    sep = fakes.add_credit(ACCOUNT, "25000", dt.date(2026, 9, 6))
    matching.match_credit(actor, t.id, sep, "owner", TODAY)
    part = fakes.add_credit(ACCOUNT, "15000", dt.date(2026, 10, 7))
    matching.match_credit(actor, t.id, part, "owner", TODAY)
    by_period = {d.period.month: d for d in rent.dues(t, TODAY) if d.period.year == 2026}
    assert by_period[9].status == "received" and by_period[9].received == D("25000")
    assert by_period[10].status == "partly_received" and by_period[10].outstanding == D("10000")
    assert by_period[11].status == "overdue"
    assert rent.arrears_total(t, TODAY) == D("35000")
    buckets = rent.arrears(t, TODAY)
    assert buckets["0-30"] == D("25000") + D("0") or buckets["31-60"] > 0
    assert sum(buckets.values()) == D("35000")
    assert by_period[12].status == "expected"


def test_match_uses_templates_and_advance(actor: AuditActor, unit: m.Unit, fakes: Any) -> None:
    t = make_active(actor, unit, dt.date(2026, 11, 1))
    entry = fakes.add_credit(ACCOUNT, "330000", dt.date(2026, 11, 6))
    rows = matching.match_credit(actor, t.id, entry, "owner", TODAY, payer_name="Asha's brother")
    assert [r.item_type for r in rows][-2:] == ["rent_due", "advance"]
    assert len(rows) == 14
    assert fakes.reclassified[0][1] == "rent_receipt"
    assert fakes.reclassified[0][2][-1] == ("advance_rent_received", D("5000"))
    assert rent.advance_held(t) == D("5000")
    with pytest.raises(Conflict):
        matching.match_credit(actor, t.id, entry, "owner", TODAY)
    with pytest.raises(Invalid):
        matching.match_credit(actor, t.id, uuid.uuid4(), "owner", TODAY)
    with pytest.raises(NotFound):
        matching.match_credit(actor, uuid.uuid4(), entry, "owner", TODAY)


def test_match_is_atomic_and_reversible(actor: AuditActor, unit: m.Unit, fakes: Any) -> None:
    t = make_active(actor, unit, dt.date(2026, 11, 1))
    entry = fakes.add_credit(ACCOUNT, "25000", dt.date(2026, 11, 6))
    fakes.fail_reclassify = True
    with pytest.raises(RuntimeError):
        matching.match_credit(actor, t.id, entry, "owner", TODAY)
    assert m.PaymentAllocation.objects.count() == 0
    fakes.fail_reclassify = False
    matching.match_credit(actor, t.id, entry, "owner", TODAY)
    assert matching.reverse_match(actor, entry) == 1
    assert fakes.reversed == [entry]
    assert rent.dues(t, TODAY)[0].received == D("0")
    with pytest.raises(Conflict):
        matching.reverse_match(actor, entry)


def test_auto_match_only_for_sole_candidate(
    actor: AuditActor, unit: m.Unit, fakes: Any, prop: m.ManagedProperty
) -> None:
    from pfm.properties.application import properties

    t = make_active(actor, unit, dt.date(2026, 11, 1))
    entry = fakes.add_credit(ACCOUNT, "25000", dt.date(2026, 11, 6))
    assert matching.try_auto_match(actor, entry, TODAY)
    assert matching.try_auto_match(actor, entry, TODAY) is None  # already matched
    assert matching.try_auto_match(actor, uuid.uuid4(), TODAY) is None
    wrong = fakes.add_credit(ACCOUNT, "123", dt.date(2026, 11, 7))
    assert matching.try_auto_match(actor, wrong, TODAY) is None
    # a second tenancy collecting into the same account: never auto-matched (OQ-7)
    u2 = properties.add_unit(actor, prop, "Flat B", "flat")
    tenancies.create_tenancy(actor, tenancy_input(u2, start_date=dt.date(2026, 11, 1)), TODAY)
    both = fakes.add_credit(ACCOUNT, "25000", dt.date(2026, 11, 8))
    assert len(matching.candidates(ACCOUNT, dt.date(2026, 11, 8))) == 2
    assert matching.try_auto_match(actor, both, TODAY) is None
    assert t.id


def test_adjustments(actor: AuditActor, unit: m.Unit) -> None:
    t = make_active(actor, unit, dt.date(2026, 10, 1))
    oct_, nov = list(m.RentDue.objects.filter(tenancy=t).order_by("period"))[:2]
    rent.adjust_rent(actor, oct_.id, "waive", D("0"), "festival")
    rent.adjust_rent(actor, nov.id, "reduce", D("20000"), "repairs")
    statuses = {d.period.month: d.status for d in rent.dues(t, TODAY) if d.period.year == 2026}
    assert statuses[10] == "waived" and rent.arrears_total(t, TODAY) == D("20000")
    assert m.RentDue.objects.get(id=nov.id).basis == "adjusted"
    with pytest.raises(Conflict):
        rent.adjust_rent(actor, nov.id, "waive", D("0"), "again")
    with pytest.raises(Invalid):
        rent.adjust_rent(actor, nov.id, "other", D("0"), "x")
    third = m.RentDue.objects.filter(tenancy=t).order_by("period")[2]
    with pytest.raises(Invalid):
        rent.adjust_rent(actor, third.id, "reduce", D("1"), " ")
    with pytest.raises(Invalid):
        rent.adjust_rent(actor, third.id, "reduce", D("99999"), "too much")
    with pytest.raises(NotFound):
        rent.adjust_rent(actor, uuid.uuid4(), "waive", D("0"), "x")


def test_grace_from_term_and_property_settings(actor: AuditActor, unit: m.Unit) -> None:
    t = make_active(actor, unit)
    assert rent.grace_days(t) == 5
    term = m.TenancyTerm.objects.get(tenancy=t)
    m.TenancyTerm.unscoped.filter(id=term.id)  # append-only: add a newer version instead
    tenancies.change_terms(
        actor, t, tenancies.TermInput(dt.date(2027, 1, 1), D("1"), 5, rent_grace_days=9), TODAY
    )
    assert rent.grace_days(t) == 9


def test_sc002_deposit_move_out(actor: AuditActor, unit: m.Unit, fakes: Any) -> None:
    t = make_active(actor, unit, dt.date(2026, 11, 1))
    deposits.receive_deposit(actor, t, D("75000"), dt.date(2026, 11, 1))
    assert deposits.held(t) == D("75000")
    deposits.start_move_out(
        actor, t, dt.date(2026, 11, 30), "ok",
        [{"kind": "cost", "amount": "11500"}],
    )  # fmt: skip
    result = deposits.settle(actor, t, TODAY)
    assert result.refund == D("63500") and result.shortfall == D("0")
    assert deposits.held(t) == D("0")
    t.refresh_from_db()
    assert t.status == "closed" and t.moved_out_on == dt.date(2026, 11, 30)
    assert fakes.refunds == [(t.id, D("63500"))]
    assert fakes.settlements[0].cost_deductions == D("11500")
    with pytest.raises(Conflict):
        deposits.settle(actor, t, TODAY)
    with pytest.raises(Conflict):
        deposits.receive_deposit(actor, t, D("1"), TODAY)
    with pytest.raises(Conflict):
        deposits.start_move_out(actor, t, TODAY, "", [])


def test_move_out_arrears_shortfall_and_paid_refund(
    actor: AuditActor, unit: m.Unit, fakes: Any
) -> None:
    t = make_active(actor, unit, dt.date(2026, 10, 1))  # Oct, Nov unpaid
    deposits.receive_deposit(actor, t, D("40000"), dt.date(2026, 10, 1))
    deposits.start_move_out(
        actor, t, dt.date(2026, 11, 30), "",
        [{"kind": "arrears", "amount": "50000"}, {"kind": "cost", "amount": "5000"}],
    )  # fmt: skip
    result = deposits.settle(actor, t, TODAY)
    assert result.refund == D("0") and result.shortfall == D("15000")
    kinds = list(m.DepositEvent.objects.filter(tenancy=t).values_list("kind", flat=True))
    assert "applied_to_arrears" in kinds and "shortfall_receivable" in kinds
    assert deposits.held(t) == D("0")
    assert sum(d.received for d in rent.dues(t, TODAY) if d.period.month in (10, 11)) == D("40000")


def test_move_out_paid_refund_and_validations(actor: AuditActor, unit: m.Unit, fakes: Any) -> None:
    t = make_active(actor, unit, dt.date(2026, 11, 1))
    with pytest.raises(NotFound):
        deposits.settle(actor, t, TODAY)
    with pytest.raises(Invalid):
        deposits.receive_deposit(actor, t, D("0"), TODAY)
    with pytest.raises(Invalid):
        deposits.start_move_out(actor, t, TODAY, "", [{"kind": "weird", "amount": "1"}])
    deposits.receive_deposit(actor, t, D("1000"), TODAY, entry_id=uuid.uuid4())
    deposits.start_move_out(actor, t, TODAY, "", [])
    deposits.settle(actor, t, TODAY, refund_account_id=uuid.uuid4())
    assert fakes.refunds == []


def test_append_only_triggers(tenancy: m.Tenancy) -> None:
    term = m.TenancyTerm.objects.get(tenancy=tenancy)
    with (
        pytest.raises(Exception, match=r"append_only|permission denied"),
        connection.cursor() as cur,
    ):
        cur.execute("UPDATE tenancy_term SET base_rent = 1 WHERE id = %s", [term.id])

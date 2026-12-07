from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal as D

import pytest

from pfm.audit.application.services import AuditActor
from pfm.properties.application import pnl, ports, properties
from pfm.properties.domain.shares import Share
from pfm.properties.infrastructure import models as m
from tests.fakes.properties_ports import Fakes

pytestmark = pytest.mark.django_db
FY = (dt.date(2026, 4, 1), dt.date(2027, 3, 31))


def line(kind: str, cat: str, amt: str) -> ports.PropertyLine:
    return ports.PropertyLine(uuid.uuid4(), kind, cat, D(amt), dt.date(2026, 8, 1))


def test_financial_year() -> None:
    assert pnl.financial_year(dt.date(2026, 11, 30)) == FY
    assert pnl.financial_year(dt.date(2027, 2, 1)) == FY
    assert pnl.include_pending() is False


def test_sc003_numbers(actor: AuditActor, prop: m.ManagedProperty, fakes: Fakes) -> None:
    fakes.lines = [
        line("income", "rent", "300000"),
        line("expense", "repairs", "48000"),
        line("expense", "tax", "40000"),
    ]
    fakes.interest = D("180000")
    fakes.valuation_value = ports.Valuation(
        D("8000000"), None, "Owner estimate", dt.date(2026, 10, 1)
    )
    res = pnl.compute(prop, *FY)
    assert res.pnl.noi == D("212000.00") and res.pnl.gross_yield == D("3.75")
    assert res.pnl.net_yield == D("2.65") and res.pnl.after_interest == D("32000.00")
    assert res.valuation_source == "Owner estimate" and len(res.line_ids) == 3
    assert res.pnl.vacancy_loss == D("0.00")  # no active units


def test_per_share_view_and_unknown_vacancy(
    actor: AuditActor, prop: m.ManagedProperty, unit: m.Unit, fakes: Fakes
) -> None:
    a, b = uuid.UUID(int=11), uuid.UUID(int=12)
    properties.set_shares(
        actor, prop, "income", dt.date(2026, 1, 1), [Share(a, D("70")), Share(b, D("30"))], ""
    )
    fakes.lines = [
        line("income", "rent", "100"),
        line("expense", "tax", "33"),
        line("recovery", "tax", "3"),
    ]
    res = pnl.compute(prop, *FY, view="share")
    assert sum((p.rental_income for p in res.by_person.values()), D(0)) == D("100.00")
    assert res.by_person[a].rental_income == D("70.00")
    assert res.pnl.expenses == {"tax": D("30.00")}
    assert res.pnl.vacancy_loss == D("0.00") or res.pnl.vacancy_loss is not None
    unit.asking_rent = None
    unit.save()
    assert pnl.compute(prop, *FY).pnl.vacancy_loss is None
    unit.asking_rent = D("30000")
    unit.save()
    assert pnl.compute(prop, *FY).pnl.vacancy_loss is not None


def test_vacancy_from_tenancies(
    actor: AuditActor, prop: m.ManagedProperty, unit: m.Unit, fakes: Fakes
) -> None:
    from pfm.properties.application import tenancies
    from tests.integration.properties.conftest import TODAY, tenancy_input

    term = tenancies.TermInput(dt.date(2026, 10, 1), D("25000"), 5)
    t = tenancies.create_tenancy(
        actor, tenancy_input(unit, start_date=dt.date(2026, 10, 1), term=term), TODAY
    )
    part = pnl.compute(prop, *FY).pnl.vacancy_loss
    assert part is not None and part > 0  # Apr to Sep vacant at the asking rent
    t.moved_out_on = None
    full = tenancies.create_tenancy  # silence unused import checks
    assert full
    m.Tenancy.objects.filter(id=t.id).update(start_date=dt.date(2026, 4, 1))
    assert pnl.compute(prop, *FY).pnl.vacancy_loss == D("0.00")
    m.Tenancy.objects.filter(id=t.id).update(
        start_date=dt.date(2025, 1, 1), moved_out_on=dt.date(2025, 6, 1), status="closed"
    )
    assert pnl.compute(prop, *FY).pnl.vacancy_loss is not None  # fully vacant, last rent known
    m.TenancyTerm.unscoped.filter(tenancy=t).count()

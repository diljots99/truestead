from __future__ import annotations

import datetime as dt
from decimal import Decimal as D
from typing import Any

import pytest

from pfm.audit.application.services import AuditActor
from pfm.properties.application import late_fees, nightly, tenancies
from pfm.properties.application.errors import Conflict, Invalid
from pfm.properties.infrastructure import models as m
from tests.integration.properties.conftest import TODAY, tenancy_input

pytestmark = pytest.mark.django_db


@pytest.fixture
def live(actor: AuditActor, unit: m.Unit) -> m.Tenancy:
    term = tenancies.TermInput(dt.date(2026, 10, 1), D("25000"), 5)
    return tenancies.create_tenancy(
        actor, tenancy_input(unit, start_date=dt.date(2026, 10, 1), term=term), TODAY
    )


def _rule(actor: AuditActor, t: m.Tenancy, **kw: Any) -> m.LateFeeRule:
    args: dict[str, Any] = {
        "covers": ["rent"], "grace_days": 5, "basis": "fixed", "value": D("500"),
        "applies_from": dt.date(2026, 10, 1),
    }  # fmt: skip
    args.update(kw)
    return late_fees.set_rule(actor, t, **args)


def test_rule_versions_and_validation(actor: AuditActor, live: m.Tenancy) -> None:
    assert (
        late_fees.current(live, TODAY) is None and late_fees.apply_nightly(actor, live, TODAY) == 0
    )
    first = _rule(actor, live)
    later = _rule(actor, live, value=D("900"), applies_from=dt.date(2026, 12, 1))
    assert late_fees.current(live, dt.date(2026, 11, 1)) == first
    assert late_fees.current(live, dt.date(2026, 12, 2)) == later
    assert [r.value for r in late_fees.history(live)] == [D("900"), D("500")]
    for bad in (
        {"covers": []}, {"covers": ["rent", "x"]}, {"basis": "weird"}, {"value": D("0")},
        {"grace_days": -1}, {"cap": D("0")},
    ):  # fmt: skip
        with pytest.raises(Invalid):
            _rule(actor, live, applies_from=dt.date(2027, 1, 1), **bad)
    with pytest.raises(Conflict):
        _rule(actor, live)
    live.status = "closed"
    with pytest.raises(Conflict):
        _rule(actor, live, applies_from=dt.date(2027, 2, 1))


def test_nightly_adds_each_fee_once_to_the_next_draft(actor: AuditActor, live: m.Tenancy) -> None:
    _rule(actor, live)
    first = late_fees.apply_nightly(actor, live, TODAY)
    assert first == 2  # October and November are overdue
    assert late_fees.apply_nightly(actor, live, TODAY) == 0
    bill = m.TenantBill.objects.get(tenancy=live, status="draft")
    assert m.TenantBillLine.objects.filter(bill=bill, kind="late_fee").count() == 2
    # once that bill is issued the lines stay; nothing is added twice
    issued = m.TenantBill.objects.get(id=bill.id)
    issued.status = "issued"
    issued.save()
    assert late_fees.apply_nightly(actor, live, TODAY) == 0


def test_new_bill_goes_to_a_free_month(actor: AuditActor, live: m.Tenancy) -> None:
    _rule(actor, live)
    taken = m.TenantBill.objects.create(tenancy=live, period=dt.date(2026, 11, 1), status="issued")
    assert taken.status == "issued"
    assert late_fees.apply_nightly(actor, live, TODAY) == 2
    assert m.TenantBill.objects.get(tenancy=live, status="draft").period == dt.date(2026, 12, 1)


def test_inactive_or_non_rent_rules_add_nothing(actor: AuditActor, live: m.Tenancy) -> None:
    _rule(actor, live, active=False)
    assert late_fees.apply_nightly(actor, live, TODAY) == 0
    _rule(actor, live, covers=["utilities"], applies_from=dt.date(2026, 11, 1))
    assert late_fees.apply_nightly(actor, live, TODAY) == 0


def test_nightly_run_reports_fee_lines(actor: AuditActor, live: m.Tenancy) -> None:
    _rule(actor, live)
    assert nightly.run(TODAY, actor).late_fee_lines == 2


def test_api_set_and_list(owner_client: Any, live: m.Tenancy) -> None:
    url = f"/api/v1/tenancies/{live.id}/late-fee-rule"
    body = {
        "covers": ["rent"], "grace_days": 3, "basis": "per_day", "value": "50", "cap": "1000",
        "applies_from": "2026-10-01",
    }  # fmt: skip
    r = owner_client.put(url, body, format="json", HTTP_IDEMPOTENCY_KEY="lf-key-0000000001")
    assert r.status_code == 201 and r.json()["cap"] == "1000"
    got = owner_client.get(url).json()
    assert got[0]["basis"] == "per_day" and got[0]["applies_from"] == "2026-10-01"
    body.update(applies_from="2026-11-01", basis="fixed", cap=None)
    r = owner_client.put(url, body, format="json", HTTP_IDEMPOTENCY_KEY="lf-key-0000000002")
    assert r.status_code == 201 and r.json()["cap"] is None


def test_an_existing_draft_receives_the_fee_lines(actor: AuditActor, live: m.Tenancy) -> None:
    from pfm.properties.application import bills

    draft = bills.draft_bill(actor, live, dt.date(2026, 12, 1))
    _rule(actor, live)
    assert late_fees.apply_nightly(actor, live, TODAY) == 2
    assert m.TenantBillLine.objects.filter(bill=draft, kind="late_fee").count() == 2

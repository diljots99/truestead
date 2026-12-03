"""T018 and T114: append-only triggers, the unique natural key, row security, and the
ObligationsPort fake and its no-op fallback."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

import pytest
from django.db import IntegrityError, connection, transaction

from pfm.common import tenancy
from pfm.investments.application import ports, sips
from pfm.investments.infrastructure.models import Holding, InvestmentTransaction, StatedValue

D = dt.date
dec = Decimal
pytestmark = pytest.mark.django_db


def test_stated_values_are_append_only(audit, make_holding):
    from pfm.investments.application import stated_values

    holding = make_holding()
    row = stated_values.record(audit, holding, D(2024, 6, 1), dec("10"), "statement")
    for sql in ("UPDATE invest_stated_value SET amount = 1", "DELETE FROM invest_stated_value"):
        with pytest.raises(Exception, match="permission denied"):
            with transaction.atomic(), connection.cursor() as cursor:
                cursor.execute(sql)
    assert StatedValue.objects.get(id=row.id).amount == dec("10")


def test_a_repeated_natural_key_is_rejected_by_the_database(make_holding, buy):
    holding = make_holding()
    first = buy(holding, D(2024, 1, 2), "10", "100")
    clone = InvestmentTransaction.objects.get(id=first.id)
    clone.pk = uuid.uuid4()
    with pytest.raises(IntegrityError), transaction.atomic():
        clone.save(force_insert=True)


def test_row_security_hides_another_households_rows(other_household, make_holding):
    make_holding()
    assert Holding.objects.count() == 1
    with tenancy.tenant_context(other_household["tenant"].id):
        assert Holding.objects.count() == 0


def test_the_obligations_port_defaults_to_a_noop_and_can_be_replaced(audit, make_holding):
    assert isinstance(ports.obligations(), ports.NoOpObligations)
    holding = make_holding()
    plan = sips.create(audit, holding, dec("1000"), 5, D(2024, 1, 5))
    assert plan.obligation_id is None
    assert sips.plan_json(plan, D(2024, 2, 1))["note"] == ports.NoOpObligations.note
    assert ports.NoOpObligations().status(uuid.uuid4()) is None

    class Fake:
        def sync_sip(self, plan: ports.SipObligation) -> uuid.UUID:
            return uuid.UUID(int=7)

        def status(self, obligation_id: uuid.UUID) -> str:
            return "paid"

    ports.set_obligations(Fake())
    try:
        active = sips.set_status(audit, plan, "paused")
        assert sips.set_status(audit, active, "active").obligation_id == uuid.UUID(int=7)
    finally:
        ports.set_obligations(ports.NoOpObligations())

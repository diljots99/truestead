"""T133: every manual transaction, valuation override, corporate action and target change is audited
(FR-030), and the audit record never carries a full identifier."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

import pytest

from pfm.audit.infrastructure.models import AuditRecord
from pfm.investments.application import allocation, corporate_actions, stated_values

D = dt.date
dec = Decimal
pytestmark = pytest.mark.django_db


def test_each_change_leaves_an_audit_record(actor, audit, fund, make_holding, buy):
    holding = make_holding(identifier="98765432/10", identifier_kind="folio")
    buy(holding, D(2024, 1, 2), "10", "100")
    stated_values.record(audit, holding, D(2024, 6, 1), dec("1500"), "statement")
    corporate_actions.apply(
        actor,
        audit,
        instrument_id=fund.id,
        kind="split",
        effective_date=D(2024, 3, 1),
        ratio_num=2,
        ratio_den=1,
    )
    allocation.set_target(audit, D(2024, 1, 1), {"equity": dec("60"), "debt": dec("40")})
    seen = set(AuditRecord.objects.values_list("action", flat=True))
    assert {"create", "stated_value", "corporate_action"} <= seen, seen
    objects = set(AuditRecord.objects.values_list("object_type", flat=True))
    assert {"investment_holding", "investment_transaction", "investment_target"} <= objects
    for record in AuditRecord.objects.all():
        assert "98765432" not in f"{record.before} {record.after}"

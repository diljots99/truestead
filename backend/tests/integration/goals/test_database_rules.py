"""Rules the database itself enforces: RLS, append-only history, one active link, triggers."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest
from django.db import DatabaseError, IntegrityError, connection, transaction

from pfm.common import tenancy
from pfm.goals.infrastructure import models as m
from tests.integration.goals.test_flows import G, make, owner_person

pytestmark = pytest.mark.django_db
DAY = dt.date(2026, 11, 30)


def goal_row(client: Any, key: str) -> m.Goal:
    return m.Goal.objects.get(id=make(client, key)["id"])


def test_one_active_link_per_source(owner_client: Any, fakes: Any) -> None:
    a, b = goal_row(owner_client, "d1"), goal_row(owner_client, "d2")
    acct = uuid.uuid4()
    kw = {
        "source_kind": "account",
        "source_id": acct,
        "linked_by": owner_person(),
        "linked_on": DAY,
    }
    m.GoalSource.objects.create(goal=a, **kw)
    with pytest.raises(IntegrityError), transaction.atomic():
        m.GoalSource.objects.create(goal=b, **kw)


def test_earmark_and_full_link_exclude_each_other_in_the_database(
    owner_client: Any, fakes: Any
) -> None:
    a, b = goal_row(owner_client, "x1"), goal_row(owner_client, "x2")
    acct = uuid.uuid4()
    m.GoalSource.objects.create(
        goal=a, source_kind="account", source_id=acct, linked_by=owner_person(), linked_on=DAY
    )
    with pytest.raises(DatabaseError), transaction.atomic():
        m.Earmark.objects.create(
            goal=b, account_id=acct, member_person_id=owner_person(), created_on=DAY
        )
    other = uuid.uuid4()
    m.Earmark.objects.create(
        goal=b, account_id=other, member_person_id=owner_person(), created_on=DAY
    )
    with pytest.raises(DatabaseError), transaction.atomic():
        m.GoalSource.objects.create(
            goal=a, source_kind="account", source_id=other, linked_by=owner_person(), linked_on=DAY
        )


def test_history_tables_are_append_only(owner_client: Any, fakes: Any) -> None:
    goal = goal_row(owner_client, "ao")
    m.GoalRateAssumption.objects.create(
        asset_type="debt", annual_rate=Decimal("0.07"), effective_from=DAY
    )
    em = m.Earmark.objects.create(
        goal=goal, account_id=uuid.uuid4(), member_person_id=owner_person(), created_on=DAY
    )
    change = m.EarmarkChange.objects.create(
        earmark=em, effective_on=DAY, amount_after=Decimal(5), delta=Decimal(5), reason="set"
    )
    snap = m.EmergencyFundSnapshot.objects.create(
        goal=goal, month=dt.date(2026, 11, 1), months_multiple=6,
        essential_average=Decimal(1), essential_basis="all_expense_categories",
        emi_total=Decimal(0), computed_target=Decimal(6), cause={},
    )  # fmt: skip
    rate = m.GoalRateAssumption.objects.first()
    for row in (change, snap, rate):
        with pytest.raises(DatabaseError), transaction.atomic():
            row.delete()
        with pytest.raises(DatabaseError), transaction.atomic():
            row.save()


def test_one_snapshot_per_goal_and_month(owner_client: Any, fakes: Any) -> None:
    goal = goal_row(owner_client, "sn")
    kw = {
        "goal": goal, "month": dt.date(2026, 11, 1), "months_multiple": 6,
        "essential_average": Decimal(1), "essential_basis": "all_expense_categories",
        "emi_total": Decimal(0), "computed_target": Decimal(6), "cause": {},
    }  # fmt: skip
    m.EmergencyFundSnapshot.objects.create(**kw)
    with pytest.raises(IntegrityError), transaction.atomic():
        m.EmergencyFundSnapshot.objects.create(**kw)


def test_one_active_emergency_fund_per_owner_scope(owner_client: Any, fakes: Any) -> None:
    make(owner_client, "ef1", type="emergency_fund", emergency_months=6, target_amount=None)
    with pytest.raises(IntegrityError), transaction.atomic():
        m.Goal.objects.create(
            name="Second", type="emergency_fund", scope="household",
            created_by_person_id=owner_person(),
            target_kind="emergency_computed", priority=9, version=1,
        )  # fmt: skip


def test_rls_hides_another_households_goals(
    owner_client: Any, fakes: Any, other_household: Any
) -> None:
    goal = goal_row(owner_client, "rls")
    assert m.Goal.objects.count() == 1
    tenancy.activate_tenant(other_household["tenant"].id)
    assert m.Goal.objects.count() == 0 and not m.Goal.objects.filter(id=goal.id).exists()
    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM goal")
        assert cursor.fetchone()[0] == 0
    assert G

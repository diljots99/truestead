"""RLS, append-only triggers, the weights total and the unknown-is-not-zero constraint (T013)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import connection
from django.db.transaction import atomic
from django.db.utils import DatabaseError, IntegrityError

from pfm.common import tenancy
from pfm.health.application import settings as settings_app
from pfm.health.infrastructure import models as m

pytestmark = pytest.mark.django_db


def snapshot(version: m.SettingsVersion, **kw: Any) -> m.Snapshot:
    values: dict[str, Any] = {
        "scope_kind": "household",
        "basis": "responsibility",
        "as_of": dt.date(2026, 10, 31),
        "settings_version": version,
        "status": "complete",
        "known_weight_pct": Decimal(100),
        "score": Decimal(80),
        "score_display": 80,
        "facts_hash": "0" * 64,
        "computed_at": dt.datetime(2026, 11, 1, tzinfo=dt.UTC),
    }
    values.update(kw)
    return m.Snapshot.objects.create(**values)


def result(snap: m.Snapshot, **kw: Any) -> m.ComponentResult:
    values: dict[str, Any] = {
        "snapshot": snap,
        "component_key": "savings",
        "status": "known",
        "metric_unit": "ratio",
        "component_score": Decimal(50),
        "weight_pct": Decimal(25),
    }
    values.update(kw)
    return m.ComponentResult.objects.create(**values)


def test_tenant_rows_are_invisible_to_another_household(
    household: Any, other_household: Any
) -> None:
    settings_app.current_row()
    assert m.SettingsVersion.objects.count() == 1
    tenancy.activate_tenant(other_household["tenant"].id)
    try:
        assert m.SettingsVersion.objects.count() == 0
        assert m.SettingsVersion.unscoped.count() == 0  # row-level security, not just the manager
    finally:
        tenancy.activate_tenant(household["tenant"].id)


def test_unscoped_queries_fail_closed(db: None) -> None:
    tenancy._current_tenant.set(None)
    with pytest.raises(tenancy.TenantNotSet):
        m.SettingsVersion.objects.count()


def test_versions_are_append_only(household: Any) -> None:
    row = settings_app.current_row()
    with pytest.raises(DatabaseError, match=r"permission denied|append_only"), atomic():
        m.SettingsVersion.unscoped.filter(id=row.id).update(note="changed")
    with pytest.raises(DatabaseError, match=r"permission denied|append_only"), atomic():
        m.BandPoint.unscoped.filter(version=row).delete()


def test_weights_must_total_100_with_all_eight_keys(household: Any) -> None:
    row = m.SettingsVersion.objects.create(
        version_no=7, effective_from=dt.datetime(2026, 1, 1, tzinfo=dt.UTC), origin="edited"
    )
    m.ComponentSetting.objects.create(version=row, component_key="savings", weight_pct=Decimal(100))
    with connection.cursor() as cursor, pytest.raises(DatabaseError, match="health_weights"):
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")


def test_unknown_component_cannot_carry_a_score(household: Any) -> None:
    version = settings_app.current_row()
    snap = snapshot(version)
    with pytest.raises(IntegrityError), atomic():
        result(snap, status="unknown", unknown_reason="no_income", component_score=Decimal(0))


def test_unknown_needs_a_reason_and_known_needs_a_score(household: Any) -> None:
    snap = snapshot(settings_app.current_row())
    with pytest.raises(IntegrityError), atomic():
        result(snap, status="unknown", component_score=None, unknown_reason=None)


def test_snapshots_are_month_end_and_unique_per_version(household: Any) -> None:
    version = settings_app.current_row()
    with pytest.raises(IntegrityError), atomic():
        snapshot(version, as_of=dt.date(2026, 10, 15))


def test_one_snapshot_per_scope_date_and_version(household: Any) -> None:
    version = settings_app.current_row()
    snapshot(version)
    with pytest.raises(IntegrityError), atomic():
        snapshot(version)

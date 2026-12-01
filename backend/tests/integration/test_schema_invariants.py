"""T101: every tenant-owned table has tenant_id NOT NULL and an enabled, forced RLS policy."""

from __future__ import annotations

import pytest
from django.apps import apps
from django.db import connection

from pfm.common.tenancy import TenantOwnedModel

pytestmark = pytest.mark.django_db


def tenant_tables() -> list[str]:
    return sorted({m._meta.db_table for m in apps.get_models() if issubclass(m, TenantOwnedModel)})


def test_the_expected_modules_are_covered() -> None:
    tables = set(tenant_tables())
    assert {
        "journal_entry",
        "journal_line",
        "ledger_account",
        "document",
        "audit_record",
        "person",
    } <= tables
    assert {
        "recurring_item",
        "expected_entry",
        "period",
        "entry_attachment",
        "entry_note",
    } <= tables
    assert len(tables) >= 19


@pytest.mark.parametrize("table", tenant_tables())
def test_tenant_id_is_not_null_and_row_level_security_is_forced(table: str) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT a.attnotnull FROM pg_attribute a WHERE a.attrelid = %s::regclass "
            "AND a.attname = 'tenant_id' AND NOT a.attisdropped",
            [table],
        )
        row = cursor.fetchone()
        assert row is not None and row[0] is True, f"{table}.tenant_id must be NOT NULL"
        cursor.execute(
            "SELECT relrowsecurity, relforcerowsecurity FROM pg_class WHERE oid = %s::regclass",
            [table],
        )
        enabled, forced = cursor.fetchone()
        assert enabled and forced, f"{table} must have row-level security enabled and forced"
        cursor.execute("SELECT count(*) FROM pg_policies WHERE tablename = %s", [table])
        assert cursor.fetchone()[0] >= 1, f"{table} has no policy"

"""T016: tenancy fails closed, both in the ORM and in the database (row-level security)."""

from __future__ import annotations

from typing import Any

import pytest
from django.db import DatabaseError, connection, transaction

from pfm.common import tenancy
from pfm.common.tenancy import TenantNotSet, current_tenant_id, tenant_context
from pfm.ledger.infrastructure.models import LedgerAccount

pytestmark = pytest.mark.django_db


def test_scoped_manager_raises_without_a_tenant(household: Any) -> None:
    tenancy.deactivate_tenant()
    with pytest.raises(TenantNotSet):
        list(LedgerAccount.objects.all())
    with pytest.raises(TenantNotSet):
        current_tenant_id()


def test_scoped_manager_only_sees_the_active_household(
    household: Any, other_household: Any
) -> None:
    mine = set(LedgerAccount.objects.values_list("tenant_id", flat=True))
    assert mine == {household["tenant"].id}


def test_rls_blocks_cross_tenant_reads_when_the_orm_filter_is_bypassed(
    household: Any, other_household: Any
) -> None:
    raw = list(LedgerAccount.unscoped.values_list("tenant_id", flat=True).distinct())
    assert raw == [household["tenant"].id]
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT count(*) FROM ledger_account WHERE tenant_id = %s",
            [str(other_household["tenant"].id)],
        )
        assert cursor.fetchone()[0] == 0


def test_rls_returns_nothing_with_no_tenant_set(household: Any) -> None:
    tenancy.deactivate_tenant()
    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM ledger_account")
        assert cursor.fetchone()[0] == 0


def test_rls_refuses_writing_another_households_rows(household: Any, other_household: Any) -> None:
    with pytest.raises(DatabaseError, match="row-level security"), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO ledger_account (id, tenant_id, code, name, type, currency, state, "
                "is_system, created_at) VALUES (gen_random_uuid(), %s, 'X', 'X', 'asset', 'INR', "
                "'active', false, now())",
                [str(other_household["tenant"].id)],
            )


def test_model_save_refuses_another_tenant(household: Any, other_household: Any) -> None:
    account = LedgerAccount(
        code="X", name="X", type="asset", tenant_id=other_household["tenant"].id
    )
    with pytest.raises(TenantNotSet):
        account.save()


def test_tenant_context_restores_previous(household: Any, other_household: Any) -> None:
    with tenant_context(other_household["tenant"].id):
        assert current_tenant_id() == other_household["tenant"].id
        assert LedgerAccount.objects.filter(code="SYS-FX").count() == 1
    assert current_tenant_id() == household["tenant"].id


def test_tenant_context_from_nothing_returns_to_nothing(other_household: Any) -> None:
    with tenant_context(other_household["tenant"].id):
        pass
    assert tenancy.get_current_tenant_id() is None
    with connection.cursor() as cursor:
        cursor.execute("SELECT current_setting('app.tenant_id', true)")
        assert cursor.fetchone()[0] == ""

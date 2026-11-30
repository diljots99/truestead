"""Seed system ledger accounts for any household that already exists (T034).

New households get them from the household-created hook (pfm.ledger.application.bootstrap).
"""

from django.db import migrations


def seed(apps, schema_editor):  # type: ignore[no-untyped-def]
    from pfm.common.tenancy import tenant_context
    from pfm.ledger.domain.system_accounts import SYSTEM_ACCOUNTS

    LedgerAccount = apps.get_model("ledger", "LedgerAccount")
    with schema_editor.connection.cursor() as cursor:
        cursor.execute("SELECT id FROM all_tenant_ids()")
        tenant_ids = [row[0] for row in cursor.fetchall()]
    for tenant_id in tenant_ids:
        with tenant_context(tenant_id):
            for code, name, type_ in SYSTEM_ACCOUNTS:
                if not LedgerAccount.objects.filter(tenant_id=tenant_id, code=code).exists():
                    LedgerAccount.objects.create(tenant_id=tenant_id, code=code, name=name,
                                                 type=type_, currency="INR", is_system=True)


class Migration(migrations.Migration):
    dependencies = [("ledger", "0002_invariants"), ("identity", "0002_rls_functions")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]

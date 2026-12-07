"""F16 reference data for households that already exist: the SYS-INSURER-RECEIVABLE system
account and the insurance starter categories. Idempotent and add-only."""

from django.db import migrations


def add(apps, schema_editor):  # type: ignore[no-untyped-def]
    from pfm.common.tenancy import tenant_context
    from pfm.ledger.application.bootstrap import bootstrap_household
    from pfm.ledger.application.categories import seed_categories

    with schema_editor.connection.cursor() as cursor:
        cursor.execute("SELECT id FROM all_tenant_ids()")
        tenant_ids = [row[0] for row in cursor.fetchall()]
    for tenant_id in tenant_ids:
        with tenant_context(tenant_id):
            bootstrap_household(tenant_id)
            seed_categories(tenant_id)


class Migration(migrations.Migration):
    dependencies = [("ledger", "0017_asset_disposal_account")]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]

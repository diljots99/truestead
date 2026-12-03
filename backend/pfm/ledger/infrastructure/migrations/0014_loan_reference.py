"""F05 reference data for households that already exist: the SYS-LOAN-PURCHASE-PENDING system
account and the version 3 starter categories (loan interest, loan charges, tax on loan charges,
interest from private loans). Both steps are idempotent and add-only."""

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
    dependencies = [("ledger", "0013_attachments_to_vault")]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]

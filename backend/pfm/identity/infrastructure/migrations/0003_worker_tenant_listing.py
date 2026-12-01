"""Let the background worker list household ids (daily jobs run once per household).

The function returns identifiers only and is SECURITY DEFINER, so the worker still cannot read
any other tenant data without activating that tenant's row-level security context.
"""

from django.db import migrations

APP_ROLE = "pfm_app"


class Migration(migrations.Migration):
    dependencies = [("identity", "0002_rls_functions")]
    operations = [
        migrations.RunSQL(
            f"GRANT EXECUTE ON FUNCTION all_tenant_ids() TO {APP_ROLE};",
            f"REVOKE EXECUTE ON FUNCTION all_tenant_ids() FROM {APP_ROLE};",
        ),
    ]

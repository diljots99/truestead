"""Household isolation plus the two lookups that must run before a household is active."""

from django.db import migrations

from pfm.common.db import ensure_app_role_sql, tenant_table_ops

TENANT_RLS = """
ALTER TABLE tenant ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON tenant
  USING (id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
  WITH CHECK (id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
"""

# Runs with the owner's rights (the migration role must have BYPASSRLS, as superusers do).
FUNCTIONS = """
CREATE OR REPLACE FUNCTION user_tenant_id(p_user integer) RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT tenant_id FROM membership WHERE user_id = p_user AND active LIMIT 1
$$;
CREATE OR REPLACE FUNCTION all_tenant_ids() RETURNS TABLE(id uuid)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT id FROM tenant ORDER BY id
$$;
REVOKE ALL ON FUNCTION all_tenant_ids() FROM PUBLIC;
"""


class Migration(migrations.Migration):
    dependencies = [("identity", "0001_initial")]
    operations = [
        migrations.RunSQL(ensure_app_role_sql(), migrations.RunSQL.noop),
        migrations.RunSQL(TENANT_RLS, "ALTER TABLE tenant DISABLE ROW LEVEL SECURITY;"
                                      "DROP POLICY tenant_isolation ON tenant;"),
        *tenant_table_ops("person"),
        *tenant_table_ops("membership"),
        migrations.RunSQL(FUNCTIONS, "DROP FUNCTION user_tenant_id(integer);"
                                     "DROP FUNCTION all_tenant_ids();"),
    ]

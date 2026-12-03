"""Lookup functions that find a household from a secret hash, for requests with no signed-in user.

They run with the owner's rights (SECURITY DEFINER) and return only the household id, so a public
or invited visitor can enter the right tenant without any other row being readable.
"""

from django.db import migrations

FUNCTIONS = """
CREATE OR REPLACE FUNCTION share_link_tenant(p_hash text) RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT tenant_id FROM report_share_link WHERE token_hash = p_hash LIMIT 1
$$;
CREATE OR REPLACE FUNCTION download_ticket_tenant(p_hash text) RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT tenant_id FROM report_download_ticket WHERE ticket_hash = p_hash LIMIT 1
$$;
CREATE OR REPLACE FUNCTION guest_invitation_tenant(p_hash text) RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public AS $$
  SELECT tenant_id FROM report_guest_grant WHERE invitation_hash = p_hash LIMIT 1
$$;
"""
DROP = (
    "DROP FUNCTION share_link_tenant(text);"
    "DROP FUNCTION download_ticket_tenant(text);"
    "DROP FUNCTION guest_invitation_tenant(text);"
)


class Migration(migrations.Migration):
    dependencies = [("reporting", "0001_reporting_f11")]
    operations = [migrations.RunSQL(FUNCTIONS, DROP)]

"""Audit records: tenant isolation and append-only (research R8)."""

from django.db import migrations

from pfm.common.db import tenant_table_ops


class Migration(migrations.Migration):
    dependencies = [("audit", "0001_initial")]
    operations = tenant_table_ops("audit_record", append_only=True)

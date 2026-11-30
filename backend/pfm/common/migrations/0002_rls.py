from django.db import migrations

from pfm.common.db import tenant_table_ops


class Migration(migrations.Migration):
    dependencies = [("common", "0001_initial")]
    operations = tenant_table_ops("idempotency_key")

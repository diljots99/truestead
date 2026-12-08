"""Row-level security for the payroll table (Principle VII: raw SQL keeps the modules apart)."""

from django.db import migrations

from pfm.common.db import tenant_table_ops


class Migration(migrations.Migration):
    dependencies = [
        ("payroll", "0001_payroll_core"),
        ("identity", "0005_reporting_f11"),
    ]

    operations = [*tenant_table_ops("payroll_payslip")]

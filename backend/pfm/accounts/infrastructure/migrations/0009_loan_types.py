"""F05: two more account types, `loan` (liability) and `loan_receivable` (asset). Only the choices
change; no data moves, so this is backward compatible."""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0008_additional_viewers")]
    operations = [
        migrations.AlterField(
            model_name="financialaccount",
            name="type",
            field=models.CharField(
                choices=[
                    ("savings", "Savings"),
                    ("current", "Current"),
                    ("salary", "Salary"),
                    ("cash_wallet", "Cash Wallet"),
                    ("prepaid_wallet", "Prepaid Wallet"),
                    ("credit_card", "Credit Card"),
                    ("fixed_deposit", "Fixed Deposit"),
                    ("recurring_deposit", "Recurring Deposit"),
                    ("loan", "Loan"),
                    ("loan_receivable", "Loan Receivable"),
                ],
                max_length=20,
            ),
        )
    ]

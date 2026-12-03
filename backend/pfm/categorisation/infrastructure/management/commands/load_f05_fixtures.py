"""Post a synthetic month of spending into a household and print the oracle (T005).

uv run python manage.py load_f05_fixtures --tenant <household id> --month 2026-11
"""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from pfm.audit.application.services import SYSTEM
from pfm.categorisation.infrastructure.synthetic import generate_month
from pfm.common.money import Money
from pfm.common.tenancy import tenant_context
from pfm.identity.application.membership import owner_actor
from pfm.ledger.application import transactions
from pfm.ledger.application.posting import PostingContext
from pfm.ledger.infrastructure.models import LedgerAccount


class Command(BaseCommand):
    help = (
        "Post a synthetic month of spending (about 300 lines over 8 accounts) and print the oracle."
    )

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--tenant", required=True)
        parser.add_argument("--month", default="2026-11", help="YYYY-MM")
        parser.add_argument("--lines", type=int, default=300)

    def handle(self, *args: Any, **options: Any) -> None:
        import uuid

        try:
            tenant_id = uuid.UUID(options["tenant"])
            month = dt.date.fromisoformat(options["month"] + "-01")
        except ValueError as exc:
            raise CommandError("--tenant is a household id and --month is YYYY-MM") from exc
        oracle: dict[str, str] = {}
        with tenant_context(tenant_id):
            owner = owner_actor()
            if owner is None:
                raise CommandError("That household has no owner.")
            accounts = [
                LedgerAccount.objects.get_or_create(
                    code=f"F05-ACC-{i}",
                    defaults={"name": f"Synthetic account {i}", "type": "asset"},
                )[0]
                for i in range(8)
            ]
            for line in generate_month(month, options["lines"]):
                entry = transactions.record(
                    transactions.TransactionRequest(
                        kind="expense",
                        date=line.date,
                        description=line.description,
                        amount=Money(line.amount),
                        from_account_id=accounts[line.account_index].id,
                    ),
                    owner,
                    PostingContext(actor=SYSTEM),
                )
                oracle[str(entry.id)] = line.expected_ref
        self.stdout.write(json.dumps(oracle))

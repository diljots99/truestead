"""Fill a household with a large synthetic ledger for performance checks (SC-001, SC-006, T098).

Creates `--entries` posted entries spread over two financial years across a handful of accounts:
mostly expenses and income, with some card bills (transfers). Synthetic data only. Entries are
inserted directly in bulk with their lines; every database invariant still runs at commit.
"""

from __future__ import annotations

import datetime as dt
import random
from decimal import Decimal
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from pfm.common.tenancy import current_tenant_id, tenant_context
from pfm.ledger.infrastructure.models import JournalEntry, JournalLine, LedgerAccount

BATCH = 2000


def seed(
    entries: int, seed_value: int = 7, end: dt.date = dt.date(2026, 11, 30), years: int = 2
) -> int:
    """Insert `entries` posted entries in the active household. Returns how many were created."""
    rng = random.Random(seed_value)  # noqa: S311  (synthetic test data, not security)
    tenant_id = current_tenant_id()  # bulk_create skips save(), so set the household ourselves
    accounts = {
        code: LedgerAccount.objects.get_or_create(
            code=code, defaults={"name": name, "type": type_}
        )[0]
        for code, name, type_ in (
            ("VOL-BANK-1", "Volume bank 1", "asset"),
            ("VOL-BANK-2", "Volume bank 2", "asset"),
            ("VOL-CARD", "Volume card", "liability"),
        )
    }
    expense = LedgerAccount.objects.get(code="SYS-HOUSEHOLD-EXPENSES")
    income = LedgerAccount.objects.get(code="SYS-HOUSEHOLD-INCOME")
    span = 365 * years
    start = end - dt.timedelta(days=span)
    banks = [accounts["VOL-BANK-1"], accounts["VOL-BANK-2"]]
    made = 0
    while made < entries:
        batch = min(BATCH, entries - made)
        new_entries, new_lines = [], []
        for _ in range(batch):
            day = start + dt.timedelta(days=rng.randrange(0, span + 1))
            amount = Decimal(rng.randrange(100, 500000)) / 100
            roll = rng.random()
            if roll < 0.70:  # expense from a bank or the card
                debit, credit, kind = expense, rng.choice([*banks, accounts["VOL-CARD"]]), "expense"
            elif roll < 0.85:  # income into a bank
                debit, credit, kind = rng.choice(banks), income, "income"
            else:  # card bill payment (a transfer)
                debit, credit, kind = accounts["VOL-CARD"], rng.choice(banks), "transfer"
            entry = JournalEntry(
                tenant_id=tenant_id,
                entry_date=day,
                description=f"Synthetic {kind}",
                kind=kind,
                state=JournalEntry.State.DRAFT,  # lines are added to drafts, then posted
                source_type=JournalEntry.SourceType.FEATURE,
                created_by="seed_volume",
                posted_by="seed_volume",
            )
            new_entries.append(entry)
            new_lines.append((entry, debit, credit, amount))
        JournalEntry.objects.bulk_create(new_entries)
        JournalLine.objects.bulk_create(
            [
                JournalLine(
                    tenant_id=tenant_id,
                    entry=entry,
                    line_no=no,
                    ledger_account=account,
                    side=side,
                    amount=amount,
                    currency="INR",
                )
                for entry, debit, credit, amount in new_lines
                for no, account, side in ((1, debit, "D"), (2, credit, "C"))
            ]
        )
        JournalEntry.objects.filter(id__in=[e.id for e in new_entries]).update(
            state=JournalEntry.State.POSTED, posted_at=timezone.now()
        )
        made += batch
    with connection.cursor() as cursor:  # fresh bulk loads need statistics, as a real ledger has
        cursor.execute("ANALYZE journal_entry")
        cursor.execute("ANALYZE journal_line")
    return made


class Command(BaseCommand):
    help = (
        "Create a large synthetic ledger (default 50,000 entries over two years) for timing tests."
    )

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--tenant", required=True, help="Household id to fill")
        parser.add_argument("--entries", type=int, default=50_000)
        parser.add_argument("--years", type=int, default=2)

    def handle(self, *args: Any, **options: Any) -> None:
        import uuid

        try:
            tenant_id = uuid.UUID(options["tenant"])
        except ValueError as exc:
            raise CommandError("--tenant must be a household id") from exc
        with tenant_context(tenant_id), transaction.atomic():
            made = seed(options["entries"], years=options["years"])
        self.stdout.write(self.style.SUCCESS(f"Created {made} synthetic entries."))

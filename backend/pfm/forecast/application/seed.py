"""Seed a development household with 12 months of synthetic forecast history (T121).

Uses synthetic figures only (matching tests/fixtures/anonymised/f11/) and starts a first forecast
run so the Forecast screens have realistic balances, items, everyday-spend history and a planted
shortfall right away.
"""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal

from django.core.cache import cache

from pfm.accounts.application import registration
from pfm.audit.application.services import AuditActor
from pfm.common.clock import household_today
from pfm.common.money import Money
from pfm.forecast.application import runs
from pfm.forecast.domain import calendar
from pfm.forecast.infrastructure import models, tasks
from pfm.identity.application.membership import Actor, current_tenant
from pfm.ledger.application import recurring, transactions
from pfm.ledger.application.posting import PostingContext
from pfm.obligations.application import obligations
from pfm.obligations.application.dto import ObligationData, TermsData


def _inr(amount: str | Decimal) -> Money:
    return Money(Decimal(amount), "INR")


def seed_household(actor: Actor) -> models.ForecastRun:
    """Create 3 liquid accounts, 12 months of postings, recurring items and a first run."""
    tenant = current_tenant()
    today = household_today(tenant.time_zone)
    start = dt.date(today.year - 1, today.month, 1)
    audit = AuditActor("system", "seed_dev_household", "cli", "")
    ctx = PostingContext(actor=audit)
    holders: list[tuple[uuid.UUID, Decimal, Decimal | None]] = [
        (actor.person_id, Decimal(100), None)
    ]

    cache.set(tasks.debounce_key(tenant.id), 1, timeout=300)
    try:
        hdfc = registration.register(
            actor,
            audit,
            registration.Registration(
                type="savings",
                nickname="HDFC Savings (Forecast)",
                currency="INR",
                open_date=start,
                holders=holders,
                institution_code="HDFC",
                last4="1001",
                opening_balance=_inr("300000.00"),
            ),
            ctx,
        ).account
        sbi = registration.register(
            actor,
            audit,
            registration.Registration(
                type="savings",
                nickname="SBI Savings (Forecast)",
                currency="INR",
                open_date=start,
                holders=holders,
                institution_code="SBI",
                last4="1002",
                opening_balance=_inr("150000.00"),
            ),
            ctx,
        ).account
        cash = registration.register(
            actor,
            audit,
            registration.Registration(
                type="cash_wallet",
                nickname="Cash Wallet (Forecast)",
                currency="INR",
                open_date=start,
                holders=holders,
                opening_balance=_inr("100000.00"),
            ),
            ctx,
        ).account

        for offset in range(12):
            month_start = calendar.add_months(start, offset)
            y, m = month_start.year, month_start.month
            transactions.record(
                transactions.TransactionRequest(
                    kind="expense",
                    date=dt.date(y, m, 3),
                    description="Home-loan EMI",
                    amount=_inr("41000.00"),
                    from_account_id=hdfc.ledger_account_id,
                ),
                actor,
                ctx,
            )
            transactions.record(
                transactions.TransactionRequest(
                    kind="expense",
                    date=dt.date(y, m, 5),
                    description="Monthly rent",
                    amount=_inr("25000.00"),
                    from_account_id=hdfc.ledger_account_id,
                ),
                actor,
                ctx,
            )
            transactions.record(
                transactions.TransactionRequest(
                    kind="expense",
                    date=dt.date(y, m, 15),
                    description="Fuel",
                    amount=_inr("1200.00"),
                    from_account_id=sbi.ledger_account_id,
                ),
                actor,
                ctx,
            )
            transactions.record(
                transactions.TransactionRequest(
                    kind="income",
                    date=dt.date(y, m, 28),
                    description="Monthly salary",
                    amount=_inr("180000.00"),
                    to_account_id=hdfc.ledger_account_id,
                ),
                actor,
                ctx,
            )

        for offset in range(10):
            month_start = calendar.add_months(start, offset)
            transactions.record(
                transactions.TransactionRequest(
                    kind="expense",
                    date=dt.date(month_start.year, month_start.month, 12),
                    description="Household groceries",
                    amount=_inr("2000.00"),
                    from_account_id=cash.ledger_account_id,
                ),
                actor,
                ctx,
            )

        transactions.record(
            transactions.TransactionRequest(
                kind="expense",
                date=today,
                description="Groceries",
                amount=_inr("500.00"),
                from_account_id=hdfc.ledger_account_id,
            ),
            actor,
            ctx,
        )

        salary_due = today - dt.timedelta(days=2)
        recurring.create(
            recurring.RecurringRequest(
                name="Monthly salary",
                kind="income",
                currency="INR",
                frequency="monthly",
                start_date=salary_due,
                amount=_inr("180000.00"),
                to_account_id=hdfc.ledger_account_id,
                anchor_day=salary_due.day,
            ),
            actor,
            audit,
        )

        models.IncomeProposal.objects.create(
            account_id=hdfc.id,
            kind="salary",
            proposed_amount=Decimal("25000.00"),
            range_low=Decimal("22000.00"),
            range_high=Decimal("28000.00"),
            day_of_month=15,
            sample_entry_ids=[],
            source_candidate_ref="seed:bonus",
        )

        next_month = calendar.add_months(today.replace(day=1), 1)
        for kind, label, acct_id, amount, anchor, sched in (
            (
                "emi",
                "Home-loan EMI",
                hdfc.id,
                Decimal("41000.00"),
                next_month.replace(day=3),
                "monthly",
            ),
            (
                "bill",
                "Monthly rent",
                hdfc.id,
                Decimal("25000.00"),
                next_month.replace(day=5),
                "monthly",
            ),
            (
                "premium",
                "Annual insurance premium",
                sbi.id,
                Decimal("200000.00"),
                today + dt.timedelta(days=10),
                "yearly",
            ),
        ):
            obligations.create(
                actor,
                audit,
                ObligationData(
                    kind=kind,
                    payee_label=label,
                    confirm_duplicate=True,
                    terms=TermsData(
                        effective_from=today,
                        schedule_kind=sched,
                        anchor_date=anchor,
                        responsible_person_id=actor.person_id,
                        amount=amount,
                        amount_is_fixed=True,
                        paying_account_id=acct_id,
                    ),
                ),
            )
    finally:
        cache.delete(tasks.debounce_key(tenant.id))

    return runs.compute("manual")

"""Add a sample investment portfolio to a development household (T032).

    manage.py seed_investments --email owner@truestead.test

Invented funds, prices and amounts only: no real financial data. Run it after `seed_dev_household`.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from pfm.audit.application.services import AuditActor
from pfm.common.clock import get_clock
from pfm.common.tenancy import tenant_context
from pfm.identity.application.membership import actor_for, user_tenant_id
from pfm.investments.application import holdings
from pfm.investments.application import transactions as txns
from pfm.investments.infrastructure.models import Instrument, PublishedPrice

SAMPLE_FUNDS = (
    ("900001", "Sample Large Cap Fund", "Equity Scheme - Large Cap Fund", "45.6789"),
    ("900002", "Sample Corporate Bond Fund", "Debt Scheme - Corporate Bond Fund", "31.2000"),
)


class Command(BaseCommand):
    help = "Add a sample investment portfolio to a development household."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--email", required=True)

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        user = get_user_model().objects.filter(email=options["email"]).first()
        tenant_id = user_tenant_id(user.pk) if user else None
        if user is None or tenant_id is None:
            raise CommandError("No household for that email. Run seed_dev_household first.")
        today = get_clock().now().date()
        with connection.cursor() as cursor:
            cursor.execute("RESET ROLE")
        try:
            instruments = [self._instrument(*fund, today) for fund in SAMPLE_FUNDS]
        finally:
            with connection.cursor() as cursor:
                cursor.execute(f"SET ROLE {settings.APP_DB_ROLE}")
        with tenant_context(tenant_id):
            actor = actor_for(user.pk)
            audit = AuditActor("user", str(user.pk), "cli", "seed_investments")
            for instrument, units, price in zip(
                instruments, ("1234.567", "500"), ("40", "28"), strict=True
            ):
                holding = holdings.create_holding(
                    actor,
                    audit,
                    holdings.HoldingSpec(
                        kind="mutual_fund",
                        display_name=instrument.name,
                        shares=[(actor.person_id, Decimal(100), None)],
                        effective_from=today - dt.timedelta(days=400),
                        instrument_id=instrument.id,
                    ),
                )
                txns.record(
                    actor,
                    audit,
                    holding,
                    txns.TxnInput(
                        "purchase",
                        today - dt.timedelta(days=365),
                        quantity=Decimal(units),
                        price=Decimal(price),
                    ),
                )
        self.stdout.write(self.style.SUCCESS("Sample investments added."))

    def _instrument(self, code: str, name: str, category: str, nav: str, today: dt.date) -> Any:
        instrument, _ = Instrument.objects.get_or_create(
            identifier_type="amfi_code",
            identifier=code,
            defaults={"kind": "mf_scheme", "name": name, "official_category": category},
        )
        PublishedPrice.objects.get_or_create(
            instrument=instrument,
            price_date=today,
            source="amfi",
            defaults={
                "price": Decimal(nav),
                "currency": "INR",
                "fetched_at": get_clock().now(),
            },
        )
        return instrument

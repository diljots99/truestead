"""Load a worked household (A, B or C) into the development household (T090). Sample data only."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from pfm.audit.application.services import AuditActor
from pfm.common.tenancy import tenant_context
from pfm.identity.application.membership import actor_for, user_tenant_id
from pfm.reporting.infrastructure import worked


class Command(BaseCommand):
    help = "Post a worked household's accounts and transactions (tests/fixtures/anonymised/f11)."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("name", choices=["A", "B", "C"])
        parser.add_argument("--owner-email", default="owner@truestead.test")

    @transaction.atomic
    def handle(self, *args: Any, **options: Any) -> None:
        folder = (
            Path(settings.BASE_DIR) / "tests" / "fixtures" / "anonymised" / "f11" / options["name"]
        )
        if not (folder / "seed" / "household.json").exists():
            raise CommandError(f"Household {options['name']} has no seed yet (see HOWTO.md).")
        user = get_user_model().objects.filter(email=options["owner_email"]).first()
        tenant_id = user_tenant_id(user.pk) if user else None
        if user is None or tenant_id is None:
            raise CommandError("Run seed_dev_household first, or pass --owner-email.")
        with tenant_context(tenant_id):
            audit = AuditActor("system", "load_worked_household", "system", "")
            ledger = worked.load(worked.read_seed(folder), actor_for(user.pk), audit)
        self.stdout.write(f"Loaded {len(ledger)} accounts from household {options['name']}.")

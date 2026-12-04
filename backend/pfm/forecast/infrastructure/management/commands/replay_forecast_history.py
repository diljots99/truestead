"""Rebuild weekly checkpoints over past weeks and measure them (fixtures and tests only)."""

from __future__ import annotations

from typing import Any

from django.core.management.base import BaseCommand, CommandError

from pfm.common.tenancy import tenant_context
from pfm.forecast.application import accuracy
from pfm.identity.application.membership import all_tenant_ids


class Command(BaseCommand):
    help = "Create one forecast checkpoint per past Monday and measure those already due."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--weeks", type=int, required=True, help="How many weeks to go back.")

    def handle(self, *args: Any, **options: Any) -> None:
        weeks = options["weeks"]
        if not 1 <= weeks <= 104:
            raise CommandError("--weeks must be from 1 to 104.")
        made = 0
        for tenant in all_tenant_ids():
            with tenant_context(tenant):
                made += accuracy.replay_history(weeks)
        self.stdout.write(self.style.SUCCESS(f"Created {made} checkpoints."))

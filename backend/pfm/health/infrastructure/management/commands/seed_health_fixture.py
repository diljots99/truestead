"""Show the score for a synthetic scenario behind fake ports (quickstart, T068).

Health stores no financial fact, so nothing is written for the figures: the scenario stands in for
the providers while the score is computed with the household's real settings."""

from __future__ import annotations

import datetime as dt
import json
import uuid
from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser

from pfm.common.tenancy import tenant_context
from pfm.health.application import compute, ports, settings
from pfm.health.application.present import computed_json
from pfm.health.infrastructure import fixture_ports

SCENARIOS = (
    "spec-worked-example",
    "investments-unknown",
    "three-unknown",
    "zero-income",
    "stale-account",
    "twelve-months",
)


class Command(BaseCommand):
    help = "Print the health score for a synthetic scenario (figures are invented)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--scenario", choices=SCENARIOS, default=SCENARIOS[0])
        parser.add_argument("--tenant", required=True, help="Household id")

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            tenant = uuid.UUID(options["tenant"])
        except ValueError as exc:
            raise CommandError("--tenant must be a household id") from exc
        data = fixture_ports.load(options["scenario"])
        as_of = dt.date.fromisoformat(data["as_of"])
        q = ports.Query(None, "responsibility", as_of, as_of, True, uuid.uuid4(), 0)
        with tenant_context(tenant):
            result = compute.compute(q, settings.current(), fixture_ports.fixture_ports(data))
        self.stdout.write(json.dumps(computed_json(result), indent=2))

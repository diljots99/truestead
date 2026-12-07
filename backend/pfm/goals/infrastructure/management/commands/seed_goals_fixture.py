"""Create the synthetic goals scenario for a household and print its overview (quickstart, T004).

Account values come from the fixture file through fake ports, so no real account is read."""

from __future__ import annotations

import datetime as dt
import json
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

from django.conf import settings as django_settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from pfm.common.tenancy import tenant_context
from pfm.goals.application import ports
from pfm.goals.application.present import overview_json
from pfm.goals.application.services import earmarks, sources
from pfm.goals.application.services import goals as goal_service
from pfm.goals.application.services import overview as overview_service
from pfm.goals.infrastructure.fixture_ports import Fakes

FIXTURE = Path("tests/fixtures/anonymised/f14/scenario.json")


class Command(BaseCommand):
    help = "Seed the synthetic goals scenario for a household (figures are invented)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--tenant", required=True, help="Household id")
        parser.add_argument("--person", required=True, help="Owner person id")
        parser.add_argument("--file", default=None, help="Scenario file (default: the F14 one)")

    def handle(self, *args: Any, **options: Any) -> None:
        from pfm.goals.application.audit import SYSTEM
        from pfm.goals.application.context import Caller

        try:
            tenant, person = uuid.UUID(options["tenant"]), uuid.UUID(options["person"])
        except ValueError as exc:
            raise CommandError("--tenant and --person must be ids") from exc
        path = Path(options["file"]) if options["file"] else self._default_path()
        if not path.exists():
            raise CommandError(f"No scenario file at {path}")
        data = json.loads(path.read_text(encoding="utf-8"))
        as_of = dt.date.fromisoformat(data["as_of"])
        fakes = Fakes()
        ids = {a["key"]: fakes.account(a["value"], label=a["label"]) for a in data["accounts"]}
        for account_id in ids.values():
            item = fakes.accounts.items[account_id]
            fakes.accounts.items[account_id] = _held_by(item, person)
        ports.bind(fakes.ports())
        try:
            with tenant_context(tenant):
                caller = Caller(person_id=person, is_owner=True, audit=SYSTEM)
                for spec in data["goals"]:
                    self._create(caller, spec, ids)
                result = overview_service.build(caller, as_of, "responsibility")
                self.stdout.write(json.dumps(overview_json(result), indent=2))
        finally:
            ports.bind(None)

    @staticmethod
    def _default_path() -> Path:
        return Path(django_settings.BASE_DIR).parent / FIXTURE

    @staticmethod
    def _create(caller: Any, spec: dict[str, Any], ids: dict[str, uuid.UUID]) -> None:
        fields = {k: v for k, v in spec.items() if k not in ("link", "earmark")}
        if "target_amount" in fields:
            fields["target_amount"] = Decimal(fields["target_amount"])
        goal = goal_service.create_goal(caller, fields)
        if spec.get("link"):
            sources.link(caller, goal.id, "account", ids[spec["link"]])
        if spec.get("earmark"):
            e = spec["earmark"]
            earmarks.set_earmark(caller, goal.id, ids[e["account"]], Decimal(e["amount"]), None)


def _held_by(item: ports.SourceValue, person: uuid.UUID) -> ports.SourceValue:
    from dataclasses import replace

    shares = {person: item.value_inr} if item.value_inr is not None else {}
    return replace(item, shares=shares)

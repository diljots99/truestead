"""Add five synthetic insurance policies to a development household (quickstart, T004).

Sample data only: invented insurers and numbers from tests/fixtures/anonymised/f16/policies.json.
"""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from pfm.audit.application.services import SYSTEM
from pfm.common.clock import household_today
from pfm.common.tenancy import tenant_context
from pfm.identity.application.membership import actor_for, user_tenant_id
from pfm.insurance.application import policies

FIXTURE = Path(settings.BASE_DIR) / "tests/fixtures/anonymised/f16/policies.json"
DEFAULT_OWNER = "owner@truestead.test"


class Command(BaseCommand):
    help = "Add five synthetic policies to the development household's owner."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--owner-email", default=DEFAULT_OWNER)

    def handle(self, *args: Any, **options: Any) -> None:
        user = get_user_model().objects.filter(email=options["owner_email"]).first()
        tenant_id = user_tenant_id(user.pk) if user else None
        if user is None or tenant_id is None:
            raise CommandError("No such household. Run seed_dev_household first.")
        today = household_today()
        specs = json.loads(FIXTURE.read_text(encoding="utf-8"))["policies"]
        with tenant_context(tenant_id):
            actor = actor_for(user.pk)
            for spec in specs:
                start = today + dt.timedelta(days=spec["term_start_offset"])
                end = start.replace(year=start.year + spec["term_years"]) - dt.timedelta(days=1)
                data: dict[str, Any] = {
                    "policy_type": spec["policy_type"],
                    "insurer_name": spec["insurer_name"],
                    "plan_name": spec["plan_name"],
                    "number": spec["number"],
                    "proposer_person_id": actor.person_id,
                    "original_start_date": start,
                    "term_start_date": start,
                    "term_end_date": end,
                    "sum_assured": spec["sum_assured"],
                    "insured": [{"person_id": actor.person_id, "role": "insured_member"}],
                    "assets": spec.get("assets", []),
                    "premium": {**spec["premium"], "first_due_date": start},
                }
                if data["sum_assured"] is not None:
                    data["sum_assured"] = Decimal(data["sum_assured"])
                data["premium"]["amount"] = Decimal(data["premium"]["amount"])
                policies.create(actor, SYSTEM, data)
        self.stdout.write(self.style.SUCCESS(f"Added {len(specs)} synthetic policies."))

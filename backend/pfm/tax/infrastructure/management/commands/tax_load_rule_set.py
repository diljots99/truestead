"""Submit and check a rule-set JSON file for a household; approve only with --approve-for-test.

    uv run python manage.py tax_load_rule_set rules.json --tenant <uuid> [--approve-for-test]

Approval by the owner through the app (with re-authentication) is the normal path; the flag exists
so a local or test household can start from a file."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from pfm.audit.application.services import SYSTEM
from pfm.common.tenancy import tenant_context
from pfm.identity.application.membership import owner_actor
from pfm.tax.application import rulesets


class Command(BaseCommand):
    help = "Submit and check a tax rule-set JSON file; optionally approve it (test mode)."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("path")
        parser.add_argument("--tenant", required=True)
        parser.add_argument("--approve-for-test", action="store_true")

    def handle(self, *args: Any, **options: Any) -> None:
        content = json.loads(Path(options["path"]).read_text(encoding="utf-8"))
        with tenant_context(uuid.UUID(options["tenant"])):
            actor = owner_actor()
            if actor is None:
                raise CommandError("That household has no active owner.")
            draft = rulesets.submit_draft(actor, SYSTEM, content["assessment_year"], content)
            self.stdout.write(f"draft {draft.id}: {draft.status}")
            if draft.status != "checked_passed":
                raise CommandError(f"Checks did not pass: {draft.check_report}")
            if options["approve_for_test"]:
                version = rulesets.approve(actor, SYSTEM, draft, "loaded from file")
                self.stdout.write(f"published version {version.version} and approved it")

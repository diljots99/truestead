"""Print how much categorisation happens by itself and how often a person has to change it (SC-001).

uv run python manage.py f05_accuracy_report --tenant <household id>
"""

from __future__ import annotations

import uuid
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from pfm.common.tenancy import tenant_context
from pfm.ledger.infrastructure.models import CategoryTag


def measure() -> dict[str, Any]:
    """The share of categorised lines set by a rule, and the share of those a person left alone."""
    latest: dict[Any, CategoryTag] = {}
    ever_rule: set[Any] = set()
    for tag in CategoryTag.objects.order_by("version"):
        latest[tag.line_id] = tag
        if tag.source == "rule":
            ever_rule.add(tag.line_id)
    total = len(latest)
    automatic = len(ever_rule)
    unchanged = sum(1 for line in ever_rule if latest[line].source == "rule")
    return {
        "categorised": total,
        "automatic": automatic,
        "automatic_share": round(automatic / total, 4) if total else 0.0,
        "unchanged": unchanged,
        "unchanged_share": round(unchanged / automatic, 4) if automatic else 0.0,
    }


class Command(BaseCommand):
    help = "Print the automatic share and the unchanged share of categorisation (SC-001)."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--tenant", required=True)

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            tenant_id = uuid.UUID(options["tenant"])
        except ValueError as exc:
            raise CommandError("--tenant must be a household id") from exc
        with tenant_context(tenant_id):
            result = measure()
        self.stdout.write(
            f"Categorised lines: {result['categorised']}\n"
            f"Set automatically: {result['automatic']} ({result['automatic_share']:.1%})\n"
            f"Left unchanged by people: {result['unchanged']} ({result['unchanged_share']:.1%})"
        )

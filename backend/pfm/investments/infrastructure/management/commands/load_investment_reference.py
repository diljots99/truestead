"""Load the shared investment reference data as the owner role (like the other loaders).

Asset-class map and purity factors ship with the code. Post Office rules are loaded from a file
the owner supplies with --post-office-rules, because their rates change by notification and must
come from the published circular, not from this repository.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection

from pfm.investments.domain.metals import PURITY_FACTORS
from pfm.investments.infrastructure.models import AssetClassMap, PostOfficeRule, PurityFactor

HERE = Path(__file__).resolve().parents[2] / "reference"


class Command(BaseCommand):
    help = "Load the asset-class map, purity factors and (optionally) Post Office rules."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--post-office-rules", help="JSON file: [{scheme_code, version, compounding, rates}]"
        )

    def handle(self, *args: Any, **options: Any) -> None:
        with connection.cursor() as cursor:
            cursor.execute("RESET ROLE")
        try:
            data = json.loads((HERE / "asset_class_map_v1.json").read_text(encoding="utf-8"))
            for category, klass in data["maps"]:
                AssetClassMap.objects.update_or_create(
                    official_category=category,
                    dataset_version=data["dataset_version"],
                    defaults={"asset_class": klass},
                )
            for purity, factor in PURITY_FACTORS.items():
                PurityFactor.objects.update_or_create(
                    purity=purity,
                    defaults={"factor": factor, "source": "standard fineness"},
                )
            if options.get("post_office_rules"):
                for rule in json.loads(Path(options["post_office_rules"]).read_text("utf-8")):
                    PostOfficeRule.objects.update_or_create(
                        scheme_code=rule["scheme_code"],
                        version=rule["version"],
                        defaults={"compounding": rule["compounding"], "rates": rule["rates"]},
                    )
        finally:
            with connection.cursor() as cursor:
                cursor.execute(f"SET ROLE {settings.APP_DB_ROLE}")
        self.stdout.write(self.style.SUCCESS("Investment reference data loaded."))


__all__ = ["Command", "Decimal"]

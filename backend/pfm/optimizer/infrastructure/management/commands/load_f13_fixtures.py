"""Run the EMI optimizer on the synthetic sample household (quickstart.md, Setup).

The sample is a stored input snapshot (`tests/fixtures/anonymised/f13/household.json`, invented
figures), not records in the database: it is evaluated with the real simulator and the result is
printed, so the figures in the quickstart can be checked without any real data.
"""

from __future__ import annotations

import json
import pathlib
from decimal import Decimal
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser

from pfm.optimizer.domain import engine
from pfm.optimizer.domain.model import (
    EvaluationRequest,
    InputSnapshot,
    canonical,
    restore,
)
from pfm.optimizer.infrastructure.adapters.loan_simulator import LoanSimulator

SAMPLE = pathlib.Path("tests/fixtures/anonymised/f13/household.json")


class Command(BaseCommand):
    help = "Evaluate the synthetic F13 sample household (no database writes)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--sample", action="store_true", help="use the bundled sample")
        parser.add_argument("--amount", default="200000", help="lump sum to evaluate")

    def handle(self, *args: Any, **options: Any) -> None:
        if not options["sample"]:
            raise CommandError("Pass --sample: only the bundled synthetic household can be loaded.")
        path = pathlib.Path(settings.BASE_DIR) / SAMPLE
        snapshot: InputSnapshot = restore(InputSnapshot, json.loads(path.read_text("utf-8")))
        request = EvaluationRequest(mode="lump_sum", amount=Decimal(options["amount"]))
        result = engine.evaluate(snapshot, request, LoanSimulator())
        doc = canonical(result)
        self.stdout.write(
            json.dumps(
                {
                    "as_of": doc["as_of"],
                    "capacity": doc["capacity"]["capacity"],
                    "proposal": doc["proposal"]["strategy_id"],
                    "strategies": len(doc["strategies"]),
                    "disclaimer": doc["disclaimer"],
                },
                indent=2,
            )
        )

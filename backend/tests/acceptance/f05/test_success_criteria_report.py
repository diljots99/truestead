"""T145: print SC-001 to SC-010 with measured values (run with `-s` to see the table)."""

from __future__ import annotations

import io
import json
import uuid
from typing import Any

import pytest
from django.core.management import call_command

from pfm.categorisation.application import engine
from pfm.categorisation.infrastructure.management.commands.f05_accuracy_report import measure
from pfm.common.tenancy import tenant_context

pytestmark = pytest.mark.django_db

PROVEN_ELSEWHERE = {
    "SC-002": "test_f05_commands (unchanged share of automatic lines)",
    "SC-003": "frontend/tests/e2e/f05/triage.spec.ts (timed keyboard flow; needs the stack)",
    "SC-004": "frontend/tests/e2e/f05/triage.spec.ts (300-line month; needs the running stack)",
    "SC-005": "tests/integration/budgets (figures equal hand-computed values)",
    "SC-006": "tests/acceptance/f05/test_us6_recurring.py",
    "SC-007": "tests/acceptance/f05/test_us7_unusual.py",
    "SC-008": "tests/integration/categorisation (rule and confidence recorded on every tag)",
    "SC-009": "tests/integration/budgets (uncategorised row in every overview)",
    "SC-010": "tests/isolation/test_f05_isolation.py",
}


def test_report(household: Any, capsys: Any) -> None:
    out = io.StringIO()
    call_command(
        "load_f05_fixtures", tenant=str(household["tenant"].id), month="2026-11", stdout=out
    )
    oracle: dict[str, str] = json.loads(out.getvalue())
    with tenant_context(household["tenant"].id):
        for entry_id in oracle:
            engine.categorise_entry(uuid.UUID(entry_id))
        result = measure()
    decidable = sum(1 for ref in oracle.values() if ref)
    rows = [
        (
            "SC-001",
            f"{result['automatic']} of {len(oracle)} lines set automatically "
            f"({result['automatic'] / len(oracle):.0%}) from the starter rules alone; "
            f"{decidable} had "
            "an obvious category (85% is the three-month target)",
        ),
        *((sc, f"proven by {where}") for sc, where in PROVEN_ELSEWHERE.items()),
    ]
    with capsys.disabled():
        print("\nF05 success criteria")
        for sc, text in rows:
            print(f"  {sc}: {text}")
    assert 0 < result["automatic"] <= decidable
    assert result["unchanged_share"] == 1.0

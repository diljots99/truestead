"""Every statement matches the hand-computed expected figures (T087, T091)."""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal as D
from pathlib import Path
from typing import Any

import pytest
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError

from pfm.audit.application.services import AuditActor
from pfm.reporting.application import positions, reports
from pfm.reporting.domain.model import ReportParams, ReportType
from pfm.reporting.domain.periods import resolve
from pfm.reporting.infrastructure import worked

pytestmark = pytest.mark.django_db
FOLDER = Path(settings.BASE_DIR) / "tests" / "fixtures" / "anonymised" / "f11" / "A"


@pytest.fixture
def actor(household: Any) -> Any:
    from pfm.identity.application.membership import actor_for

    return actor_for(household["owner"].pk)


def test_household_a_matches_the_hand_computed_figures(actor: Any, household: Any) -> None:
    expected = json.loads((FOLDER / "expected" / "statements.json").read_text("utf-8"))
    worked.load(worked.read_seed(FOLDER), actor, AuditActor("user", str(actor.user_id), "api", ""))
    period = resolve("custom", start=dt.date(2026, 4, 1), end=dt.date(2026, 6, 30))

    pnl = reports.run(actor, ReportParams(ReportType.INCOME_EXPENSE, period))
    totals = pnl.statements[0].totals
    assert totals["income"] == (D(expected["income_expense"]["income"]),)
    assert totals["expenses"] == (D(expected["income_expense"]["expenses"]),)
    assert totals["net_savings"] == (D(expected["income_expense"]["net_savings"]),)

    sheet = reports.run(actor, ReportParams(ReportType.BALANCE_SHEET, period))
    sheet_totals = sheet.statements[0].totals
    assert sheet_totals["assets"] == (D(expected["balance_sheet"]["assets"]),)
    assert sheet_totals["net_worth"] == (D(expected["balance_sheet"]["net_worth"]),)
    by_name = {ln.label: ln.values[0] for s in sheet.statements[0].sections for ln in s.lines}
    for name, amount in expected["accounts"].items():
        assert by_name[name] == D(amount)

    for kind in (ReportType.CASH_FLOW, ReportType.TRIAL_BALANCE, ReportType.BALANCE_SHEET):
        out = reports.run(actor, ReportParams(kind, period))
        assert all(c.ok for c in out.checks), (kind, [c for c in out.checks if not c.ok])
    worth = positions.for_actor(actor).net_worth(dt.date(2026, 6, 30))
    assert worth.net_worth == D(expected["balance_sheet"]["net_worth"])


def test_the_command_loads_a_household_and_refuses_what_is_missing(household: Any) -> None:
    call_command("load_worked_household", "A", "--owner-email", "owner@example.test")
    with pytest.raises(CommandError, match="no seed yet"):
        call_command("load_worked_household", "B")
    with pytest.raises(CommandError, match="seed_dev_household"):
        call_command("load_worked_household", "A", "--owner-email", "nobody@example.test")

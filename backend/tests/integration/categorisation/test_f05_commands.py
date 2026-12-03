"""T005, T050: the synthetic month, its oracle and the accuracy report (SC-001)."""

from __future__ import annotations

import datetime as dt
import io
import json
import uuid
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from pfm.categorisation.application import engine
from pfm.categorisation.infrastructure.management.commands.f05_accuracy_report import measure
from pfm.categorisation.infrastructure.synthetic import generate_month

pytestmark = pytest.mark.django_db


def test_the_synthetic_month_is_repeatable_and_has_an_oracle() -> None:
    first = generate_month(dt.date(2026, 11, 1))
    assert first == generate_month(dt.date(2026, 11, 1))
    assert len(first) == 300 and {line.account_index for line in first} == set(range(8))
    assert any(line.expected_ref == "" for line in first)
    assert all(dt.date(2026, 11, 1) <= line.date <= dt.date(2026, 11, 28) for line in first)


def test_loading_then_categorising_then_reporting(household: Any) -> None:
    out = io.StringIO()
    tenant = str(household["tenant"].id)
    call_command("load_f05_fixtures", tenant=tenant, month="2026-11", lines=40, stdout=out)
    oracle: dict[str, str] = json.loads(out.getvalue())
    assert len(oracle) == 40
    from pfm.common.tenancy import tenant_context

    with tenant_context(household["tenant"].id):
        for entry_id in oracle:
            engine.categorise_entry(uuid.UUID(entry_id))
        result = measure()
    assert result["automatic"] > 0 and 0 < result["automatic_share"] <= 1
    assert result["unchanged_share"] == 1.0
    report = io.StringIO()
    call_command("f05_accuracy_report", tenant=tenant, stdout=report)
    assert "Set automatically" in report.getvalue()


def test_the_commands_refuse_a_bad_household_and_month(household: Any) -> None:
    with pytest.raises(CommandError):
        call_command("f05_accuracy_report", tenant="nope")
    with pytest.raises(CommandError):
        call_command("load_f05_fixtures", tenant="nope")
    with pytest.raises(CommandError):
        call_command("load_f05_fixtures", tenant=str(household["tenant"].id), month="x")
    with pytest.raises(CommandError, match="no owner"):
        call_command("load_f05_fixtures", tenant=str(uuid.uuid4()), lines=1)


def test_an_empty_household_reports_zeros(household: Any) -> None:
    out = io.StringIO()
    call_command("f05_accuracy_report", tenant=str(household["tenant"].id), stdout=out)
    assert "Categorised lines: 0" in out.getvalue()
    from pfm.common.tenancy import tenant_context

    with tenant_context(household["tenant"].id):
        assert measure()["automatic_share"] == 0.0


def test_a_line_a_person_chose_is_not_counted_as_automatic(household: Any, poster: Any) -> None:
    from pfm.audit.application.services import SYSTEM
    from pfm.ledger.application import categories
    from pfm.ledger.infrastructure.models import Category

    entry = poster("Chosen by hand")
    categories.tag_line(
        entry.lines.get(ledger_account__type="expense"),
        Category.objects.get(template_ref="exp.groceries"),
        source="owner",
        actor=SYSTEM,
    )
    assert measure()["automatic"] == 0 and measure()["categorised"] == 1

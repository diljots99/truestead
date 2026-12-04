"""Data control (constitution Principle X): what the household export carries and delete removes.

The plans a person typed in belong to them and travel with the export. Runs, projected rows,
flags and accuracy records are derived: they are left out of the export and removed on delete.
The identity module has no export or delete interface yet (docs/pending-work.md), so these two
functions are what it will call.
"""

from __future__ import annotations

from typing import Any

from django.db import connection, transaction

from pfm.forecast.application import planning, scenarios
from pfm.forecast.application import settings as settings_service
from pfm.forecast.infrastructure import models


def export_plans() -> dict[str, Any]:
    return {
        "settings": settings_service.as_dict(settings_service.get()),
        "account_minimums": [planning.minimum_json(r) for r in planning.list_minimums()],
        "planned_items": [
            planning.planned_json(r) for r in models.PlannedItem.objects.order_by("first_date")
        ],
        "scenarios": [
            {
                **scenarios.scenario_json(s),
                "overrides": [scenarios.override_json(o) for o in s.overrides.all()],
            }
            for s in models.Scenario.objects.order_by("name")
        ],
        "outlier_decisions": [
            {"entry_id": str(o.entry_id), "include": o.include}
            for o in models.OutlierDecision.objects.order_by("entry_id")
        ],
        "income_streams": [
            {"recurring_item_id": str(s.recurring_item_id), "role": s.role}
            for s in models.IncomeStream.objects.order_by("created_at")
        ],
        "income_proposals": [
            planning.proposal_json(p) for p in models.IncomeProposal.objects.order_by("created_at")
        ],
    }


def erase_all() -> dict[str, int]:
    """Remove everything the forecast holds for the household; returns the rows removed by kind."""
    counts: dict[str, int] = {}
    with transaction.atomic(), connection.cursor() as cursor:
        # The accuracy tables refuse deletes through a trigger. A verified household delete runs
        # under the owner role, which lifts that trigger for this one transaction.
        tables = ("fc_accuracy_measurement", "fc_accuracy_record")
        for table in tables:
            cursor.execute(f"ALTER TABLE {table} DISABLE TRIGGER {table}_append_only")
            cursor.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed table names
            counts[table] = cursor.rowcount
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")
        for table in tables:
            cursor.execute(f"ALTER TABLE {table} ENABLE TRIGGER {table}_append_only")
    for name, model in (
        ("flags", models.BalanceFlag),
        ("runs", models.ForecastRun),
        ("scenarios", models.Scenario),
        ("planned_items", models.PlannedItem),
        ("outlier_decisions", models.OutlierDecision),
        ("income_streams", models.IncomeStream),
        ("income_proposals", models.IncomeProposal),
        ("account_minimums", models.AccountMinimum),
        ("settings", models.ForecastSetting),
    ):
        deleted, _ = model.objects.all().delete()
        counts[name] = deleted
    return counts

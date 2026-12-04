"""Scenarios: named what-if changes applied to a copy of the base (research R10).

Computed on read from the current base snapshot, so they follow current data and never change it.
"""

from __future__ import annotations

import dataclasses
import datetime as dt
import uuid
from typing import Any

from django.db import transaction

from pfm.audit.application.services import AuditActor, record_audit
from pfm.common.problems import Conflict, NotVisible
from pfm.forecast.application import planning, runs
from pfm.forecast.application import snapshot as snapshot_service
from pfm.forecast.application.errors import Invalid, LimitReached
from pfm.forecast.domain import calendar, engine
from pfm.forecast.domain import model as m
from pfm.forecast.domain import scenarios as overlay
from pfm.forecast.infrastructure import models

MAX_SCENARIOS = 20


def scenario_json(row: models.Scenario) -> dict[str, Any]:
    return {"id": str(row.id), "name": row.name, "note": row.note, "state": row.state}


def override_json(row: models.ScenarioOverride) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "scenario_id": str(row.scenario_id),
        "kind": row.kind,
        "source_ref": row.source_ref,
        "from_date": row.from_date.isoformat(),
        "to_date": row.to_date.isoformat() if row.to_date else None,
        "new_amount": None if row.new_amount is None else format(row.new_amount, "f"),
        "shift_days": row.shift_days,
    }


def get(scenario_id: uuid.UUID) -> models.Scenario:
    row: models.Scenario | None = models.Scenario.objects.filter(id=scenario_id).first()
    if row is None:
        raise NotVisible("No such scenario.")
    return row


def list_scenarios(state: str = "active") -> list[models.Scenario]:
    return list(models.Scenario.objects.filter(state=state).order_by("name"))


def create(name: str, note: str | None, audit: AuditActor) -> models.Scenario:
    name = (name or "").strip()
    if not name:
        raise Invalid("A scenario needs a name.")
    if models.Scenario.objects.filter(state="active").count() >= MAX_SCENARIOS:
        raise LimitReached("You can keep up to 20 active scenarios.")
    if models.Scenario.objects.filter(state="active", name=name).exists():
        raise Conflict("You already have a scenario with that name.")
    with transaction.atomic():
        row: models.Scenario = models.Scenario.objects.create(
            name=name, note=note, created_by=audit.actor_id
        )
        record_audit(
            audit,
            "forecast.scenario.created",
            "forecast_scenario",
            row.id,
            None,
            scenario_json(row),
        )
    return row


def update(row: models.Scenario, data: dict[str, Any], audit: AuditActor) -> models.Scenario:
    before = scenario_json(row)
    if "name" in data:
        name = str(data["name"]).strip()
        if not name:
            raise Invalid("A scenario needs a name.")
        if models.Scenario.objects.filter(state="active", name=name).exclude(id=row.id).exists():
            raise Conflict("You already have a scenario with that name.")
        row.name = name
    if "note" in data:
        row.note = data["note"]
    if "state" in data:
        if data["state"] not in ("active", "archived"):
            raise Invalid("state must be active or archived.")
        row.state = data["state"]
    row.save()
    record_audit(
        audit, "forecast.scenario.changed", "forecast_scenario", row.id, before, scenario_json(row)
    )
    return row


def add_override(
    scenario: models.Scenario, data: dict[str, Any], audit: AuditActor
) -> models.ScenarioOverride:
    kind = data.get("kind")
    if kind not in overlay.KINDS:
        raise Invalid("kind is not one of the allowed values.")
    if planning.scenario_changes(scenario) >= planning.MAX_SCENARIO_CHANGES:
        raise LimitReached("A scenario can hold up to 50 changes.")
    today = runs.current().as_of_date
    first = data.get("from_date")
    if not isinstance(first, dt.date) or not (
        calendar.add_months(today, -1) <= first <= calendar.add_months(today, 12)
    ):
        raise Invalid("from_date must be within one month back and twelve months ahead.")
    ref = str(data.get("source_ref", ""))
    snapshot, _ = runs.snapshot_of(runs.current())
    if not any(i.source_ref == ref for i in snapshot.items):
        raise Invalid("That source is not in the current forecast.")
    amount = data.get("new_amount")
    if kind in ("change_amount", "change_income"):
        amount = planning._decimal("new_amount", amount)
    shift = data.get("shift_days")
    if kind == "shift_date" and (
        not isinstance(shift, int) or isinstance(shift, bool) or not -31 <= shift <= 31
    ):
        raise Invalid("shift_days must be a whole number from -31 to 31.")
    with transaction.atomic():
        row: models.ScenarioOverride = models.ScenarioOverride.objects.create(
            scenario=scenario,
            kind=kind,
            source_ref=ref,
            from_date=first,
            to_date=data.get("to_date"),
            new_amount=amount if kind in ("change_amount", "change_income") else None,
            shift_days=shift if kind == "shift_date" else None,
            created_by=audit.actor_id,
        )
        record_audit(
            audit,
            "forecast.scenario.override_added",
            "forecast_scenario_override",
            row.id,
            None,
            override_json(row),
        )
    return row


def delete_override(scenario: models.Scenario, override_id: uuid.UUID, audit: AuditActor) -> None:
    row: models.ScenarioOverride | None = scenario.overrides.filter(id=override_id).first()
    if row is None:
        raise NotVisible("No such change in this scenario.")
    before = override_json(row)
    row.delete()
    record_audit(
        audit,
        "forecast.scenario.override_deleted",
        "forecast_scenario_override",
        override_id,
        before,
        None,
    )


def build(scenario: models.Scenario, snapshot: m.Snapshot) -> tuple[m.Snapshot, tuple[str, ...]]:
    rows = list(scenario.planned_items.filter(state="active"))
    tracked = {a.id for a in snapshot.accounts if a.balance is not None}
    end = calendar.add_months(snapshot.as_of, 12)
    added = snapshot_service.planned_items(rows, snapshot.as_of, end, tracked)
    overrides = [
        overlay.Override(
            str(o.id), o.kind, o.source_ref, o.from_date, o.to_date, o.new_amount, o.shift_days
        )
        for o in scenario.overrides.all()
    ]
    return overlay.apply_overlay(snapshot, added, overrides)


def comparison(scenario: models.Scenario) -> dict[str, Any]:
    run = runs.current()
    snapshot, params = runs.snapshot_of(run)
    base = engine.build_forecast(snapshot, params)
    modified, missing = build(scenario, snapshot)
    result = engine.build_forecast(modified, params)
    diff = overlay.compare(base, result)
    return {
        "scenario": scenario_json(scenario),
        "run": run,
        "diff": diff,
        "not_applying": list(missing),
        "result": dataclasses.replace(result, extra={}),
    }

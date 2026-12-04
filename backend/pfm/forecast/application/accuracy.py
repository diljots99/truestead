"""Weekly checkpoints and their measurement against what happened (T116, research R11)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from pfm.common.clock import get_clock, household_today
from pfm.forecast.application import ports as ports_mod
from pfm.forecast.application import runs
from pfm.forecast.domain import accuracy as stats
from pfm.forecast.domain import model as m
from pfm.forecast.infrastructure import models
from pfm.identity.application.membership import current_tenant

HORIZON_DAYS = 30
LARGE_OUTFLOW = Decimal(10000)


def record_checkpoint(run: models.ForecastRun) -> models.AccuracyRecord | None:
    """Store the accuracy record of a checkpoint run: its 30-day projected total and range."""
    snapshot, _ = runs.snapshot_of(run)
    result = runs.replay(run)
    target = run.as_of_date + dt.timedelta(days=HORIZON_DAYS)
    row = next(
        (r for r in result.balances if r.series == "total_responsibility" and r.day == target),
        None,
    )
    if row is None:
        return None
    existing: models.AccuracyRecord | None = models.AccuracyRecord.objects.filter(
        made_on=run.as_of_date
    ).first()
    if existing is not None:
        return existing
    created: models.AccuracyRecord = models.AccuracyRecord.objects.create(
        checkpoint_run_id=run.id,
        made_on=run.as_of_date,
        due_on=target,
        account_ids=sorted(a.id for a in snapshot.accounts if a.balance is not None),
        projected_total=row.expected,
        projected_low=row.low,
        projected_high=row.high,
        input_hash=run.input_hash,
    )
    return created


def make_checkpoint() -> models.AccuracyRecord | None:
    run = runs.compute("checkpoint", role="checkpoint")
    if run.role != "checkpoint":  # the run failed; nothing to measure
        return None
    return record_checkpoint(run)


def measure_due(today: dt.date | None = None) -> int:
    """Write a measurement for every record that is due and not yet measured."""
    day = today or household_today(current_tenant().time_zone)
    actuals = ports_mod.get().actuals
    done = 0
    pending = models.AccuracyRecord.objects.filter(due_on__lte=day, measurement__isnull=True)
    for record in pending.order_by("due_on"):
        ids = [str(a) for a in record.account_ids]
        closed = actuals.closed(ids, record.due_on)
        actual = None if closed else actuals.total_balance(ids, record.due_on)
        if closed or actual is None:
            reason = "an account was closed" if closed else "the actual balance was not available"
            models.AccuracyMeasurement.objects.create(
                record=record, status="unmeasurable", reason=reason, measured_at=get_clock().now()
            )
        else:
            outcome = stats.measure(
                record.projected_total, record.projected_low, record.projected_high, actual
            )
            models.AccuracyMeasurement.objects.create(
                record=record,
                status="measured",
                actual_total=actual,
                error=outcome.error,
                error_pct=outcome.error_pct,
                within_range=outcome.within_range,
                measured_at=get_clock().now(),
            )
        done += 1
    return done


def summary() -> dict[str, Any]:
    rows = models.AccuracyMeasurement.objects.filter(status="measured")
    measures = [
        stats.Measure(r.error or Decimal(0), r.error_pct, bool(r.within_range)) for r in rows
    ]
    out = stats.summary(measures)
    out["unmeasurable"] = models.AccuracyMeasurement.objects.filter(status="unmeasurable").count()
    return out


def records() -> list[models.AccuracyRecord]:
    return list(
        models.AccuracyRecord.objects.select_related("measurement").order_by("-made_on")[:200]
    )


def causes(record: models.AccuracyRecord) -> list[dict[str, Any]]:
    """For a large miss only: what the actual entries say about the difference."""
    measurement = getattr(record, "measurement", None)
    if measurement is None or measurement.within_range is not False:
        return []
    run = models.ForecastRun.objects.filter(id=record.checkpoint_run_id).first()
    if run is None or run.snapshot is None:
        return []
    projected = [i for i in runs.replay(run).items if i.item_date <= record.due_on]
    actual = ports_mod.get().actuals.entries(
        [str(a) for a in record.account_ids], record.made_on, record.due_on
    )
    rows = [(a.account_id, a.day, a.direction, a.amount, a.label) for a in actual]
    return stats.miss_causes(projected, rows, LARGE_OUTFLOW)


def replay_history(weeks: int) -> int:
    """Fixtures and tests: one checkpoint per Monday going back `weeks` weeks, then measure them."""
    from pfm.forecast.application import settings as settings_service
    from pfm.forecast.application import snapshot as snapshot_service
    from pfm.forecast.domain import engine

    today = household_today(current_tenant().time_zone)
    monday = today - dt.timedelta(days=today.weekday())
    made = 0
    params = settings_service.parameters()
    for n in range(weeks, 0, -1):
        as_of = monday - dt.timedelta(weeks=n)
        snap = snapshot_service.build(as_of, None, params)
        result = engine.build_forecast(snap, params)
        run = models.ForecastRun.objects.create(
            role="checkpoint",
            trigger="checkpoint",
            as_of_date=as_of,
            engine_version=m.ENGINE_VERSION,
            input_hash=m.snapshot_hash(snap, params),
            snapshot=m.canonical_snapshot(snap, params),
            headline={},
        )
        made += record_checkpoint(run) is not None
        del result
    measure_due(today)
    return made

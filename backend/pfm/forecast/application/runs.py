"""Compute, store, supersede and replay forecast runs (T019, research R2, R12)."""

from __future__ import annotations

import time
from typing import Any

from pfm.common.clock import get_clock, household_today
from pfm.forecast.application import flags as flag_service
from pfm.forecast.application import settings as settings_service
from pfm.forecast.application import snapshot as snapshot_service
from pfm.forecast.application.errors import NoForecastYet
from pfm.forecast.domain import engine
from pfm.forecast.domain import model as m
from pfm.forecast.infrastructure import models, repositories
from pfm.identity.application.membership import current_tenant, owner_actor


def headline(result: m.Result) -> dict[str, Any]:
    return {
        "horizons": m.to_plain(result.headline),
        "open_flags": len(result.flags),
        "warnings": m.to_plain(result.warnings),
    }


def compute(trigger: str = "manual", role: str = "current") -> models.ForecastRun:
    """Run the engine on a fresh snapshot. A failed run never replaces the current one."""
    if not repositories.try_lock():
        existing = repositories.current_run()  # coalesced: another run is in progress
        if existing is None:
            raise NoForecastYet("A forecast is being computed. Try again in a moment.")
        return existing
    started = time.monotonic()
    as_of = household_today(current_tenant().time_zone)
    actor = owner_actor()
    person = actor.person_id if actor else None
    try:
        params = settings_service.parameters()
        snapshot = snapshot_service.build(as_of, person, params)
        plain = m.canonical_snapshot(snapshot, params)
        result = engine.build_forecast(snapshot, params)
    except Exception as exc:
        return repositories.store_run(
            role="failed",
            trigger=trigger,
            as_of=as_of,
            snapshot_plain=None,
            input_hash="",
            result=None,
            headline={},
            duration_ms=int((time.monotonic() - started) * 1000),
            failure_reason=f"{type(exc).__name__}: {exc}"[:500],
        )
    run = repositories.store_run(
        role=role,
        trigger=trigger,
        as_of=as_of,
        snapshot_plain=plain,
        input_hash=m.snapshot_hash(snapshot, params),
        result=result,
        headline=headline(result),
        duration_ms=int((time.monotonic() - started) * 1000),
    )
    if role == "current":
        flag_service.sync(result.flags, run.id, as_of)
    return run


def snapshot_of(run: models.ForecastRun) -> tuple[m.Snapshot, m.Parameters]:
    if run.snapshot is None:
        raise NoForecastYet("The inputs of this run were dropped after retention.")
    return m.snapshot_from_plain(run.snapshot)


def replay(run: models.ForecastRun) -> m.Result:
    """Rebuild the result from the stored snapshot; it equals the stored result (FR-007)."""
    snapshot, params = snapshot_of(run)
    return engine.build_forecast(snapshot, params)


def matches(run: models.ForecastRun) -> bool:
    return repositories.result_hash(replay(run)) == run.result_hash


def current() -> models.ForecastRun:
    run = repositories.current_run()
    if run is None:
        raise NoForecastYet("No forecast yet. It is computed after your first refresh.")
    return run


def status(run: models.ForecastRun) -> dict[str, Any]:
    """`fresh`, or `stale` with the age and reason when a later refresh failed (Principle V)."""
    failure = repositories.latest_failure_after(run.computed_at)
    age = int((get_clock().now() - run.computed_at).total_seconds())
    if failure is None:
        return {"status": "fresh", "age_seconds": age, "reason": None}
    return {"status": "stale", "age_seconds": age, "reason": failure.failure_reason}

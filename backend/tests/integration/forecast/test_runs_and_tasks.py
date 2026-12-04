"""Run lifecycle, alerts, the public interface, accuracy and background tasks (T010, T011, T049)."""

from __future__ import annotations

import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.common.clock import FixedClock, set_clock
from pfm.common.tenancy import current_tenant_id
from pfm.forecast.application import accuracy, refresh, runs
from pfm.forecast.application.errors import NoForecastYet
from pfm.forecast.infrastructure import models, repositories, tasks, wiring
from pfm.forecast.infrastructure.wiring import ForecastHeadlineSource
from tests.integration.forecast.conftest import MAIN, TODAY, planned
from tests.integration.forecast.test_api_flow import BASE
from tests.integration.forecast.test_api_flow import refresh as api_refresh
from tests.support import forecast_fakes as fakes

pytestmark = pytest.mark.django_db


def test_a_failed_run_never_replaces_the_current_one(
    owner_client: APIClient, shortfall: Any
) -> None:
    good = runs.compute("manual")
    assert good.role == "current"
    shortfall.sources[0].items = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("source down"))
    set_clock(FixedClock(dt.datetime(2026, 11, 30, 18, 0, tzinfo=dt.UTC)))
    failed = runs.compute("nightly")
    assert failed.role == "failed"
    assert "source down" in (failed.failure_reason or "")
    assert runs.current().id == good.id
    body = owner_client.get(BASE).json()
    assert body["status"] == "stale"
    assert "source down" in body["stale_reason"]
    assert body["run_id"] == str(good.id)


def test_no_current_run_after_only_a_failure(owner_client: APIClient, shortfall: Any) -> None:
    shortfall.sources[0].items = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down"))
    assert runs.compute("manual").role == "failed"
    with pytest.raises(NoForecastYet):
        runs.current()
    assert owner_client.get(BASE).status_code == 404


def test_only_one_run_at_a_time(shortfall: Any, monkeypatch: Any) -> None:
    monkeypatch.setattr(repositories, "try_lock", lambda: False)
    with pytest.raises(NoForecastYet):
        runs.compute("event")
    monkeypatch.undo()
    first = runs.compute("manual")
    monkeypatch.setattr(repositories, "try_lock", lambda: False)
    assert runs.compute("event").id == first.id


def test_a_run_replays_to_the_same_result(shortfall: Any) -> None:
    run = runs.compute("manual")
    assert runs.matches(run)
    run.snapshot = None
    with pytest.raises(NoForecastYet):
        runs.snapshot_of(run)


def test_alerts_go_out_once_then_clear(owner_client: APIClient, shortfall: Any) -> None:
    api_refresh(owner_client)
    api_refresh(owner_client)
    alerts = shortfall.alerts
    assert alerts.raised == [(MAIN, dt.date(2026, 12, 10), "negative")]
    # A shortfall that grew by more than the threshold alerts again; the first alert is withdrawn.
    shortfall.sources[0]._items[0] = planned(
        dt.date(2026, 12, 10), MAIN, "out", 75000, "obligation:rent"
    )
    api_refresh(owner_client)
    assert len(alerts.raised) == 2 and alerts.cleared == ["alert-1"]
    shortfall.sources[0]._items.clear()
    api_refresh(owner_client)
    assert alerts.cleared == ["alert-1", "alert-2"]
    assert owner_client.get(f"{BASE}/flags").json()["results"] == []


def test_debounced_refresh(
    shortfall: Any, monkeypatch: Any, django_capture_on_commit_callbacks: Any
) -> None:
    from django.core.cache import cache

    cache.clear()
    sent: list[Any] = []
    monkeypatch.setattr(tasks.refresh_forecast, "apply_async", lambda **kw: sent.append(kw))
    tenant = current_tenant_id()
    with django_capture_on_commit_callbacks(execute=True):
        assert refresh.mark_dirty(tenant) is True
        assert refresh.mark_dirty(tenant) is False
        refresh.on_event(type("E", (), {"tenant_id": tenant})())
    assert sent == [{"args": [str(tenant)], "countdown": 15}]


def test_tasks(shortfall: Any) -> None:
    tenant = str(current_tenant_id())
    assert tasks.refresh_forecast(tenant) == "current"
    assert tasks.nightly() >= 1
    assert tasks.checkpoint_weekly() >= 1
    assert tasks.measure_due() == 0
    assert tasks.retention() == 0


def test_retention_drops_old_runs_and_snapshots(shortfall: Any) -> None:
    old = dt.datetime(2026, 11, 1, tzinfo=dt.UTC)
    stale = runs.compute("manual")
    runs.compute("manual")  # supersedes the first
    very_old = dt.datetime(2025, 9, 1, tzinfo=dt.UTC)
    models.ForecastRun.objects.filter(id=stale.id).update(computed_at=old)
    checkpoint = runs.compute("checkpoint", role="checkpoint")
    models.ForecastRun.objects.filter(id=checkpoint.id).update(computed_at=very_old)
    deleted, dropped = tasks.retain()
    assert deleted >= 1 and dropped == 1
    assert models.ForecastRun.objects.get(id=checkpoint.id).snapshot is None
    assert not models.ForecastRun.objects.filter(id=stale.id).exists()
    assert tasks.retain() == (0, 0)


def test_headline_for_the_net_worth_tile(shortfall: Any) -> None:
    source = ForecastHeadlineSource()
    assert source.headline(TODAY, 6) is None
    runs.compute("manual")
    headline = source.headline(TODAY, 6)
    assert headline is not None
    assert headline.projected_net_worth > 0 and headline.forecast_as_of == TODAY
    shortfall.worth = fakes.FakeWorth(None, None, None)
    runs.compute("manual")
    assert source.headline(TODAY, 6) is None


def test_wiring_registers_the_source_and_event(shortfall: Any) -> None:
    from pfm.common import registry

    with pytest.raises(registry.RegistryError):
        wiring.register()  # the app already registered it at startup
    assert isinstance(registry.source("forecast"), ForecastHeadlineSource)


def test_accuracy_checkpoint_then_measure(owner_client: APIClient, shortfall: Any) -> None:
    record = accuracy.make_checkpoint()
    assert record is not None and record.due_on == TODAY + dt.timedelta(days=30)
    assert accuracy.make_checkpoint() is not None  # the same week keeps its first record
    assert models.AccuracyRecord.objects.count() == 1
    due = record.due_on
    assert accuracy.measure_due(TODAY) == 0
    shortfall.actuals.balances[due] = Decimal(10000)
    assert accuracy.measure_due(due) == 1
    measured = owner_client.get(f"{BASE}/accuracy/records").json()["results"][0]
    assert measured["status"] == "measured"
    assert measured["within_range"] is False
    assert measured["actual"]["amount"] == "10000.00"
    assert measured["causes"] is not None


def test_accuracy_is_unmeasurable_when_data_is_missing(shortfall: Any) -> None:
    record = accuracy.make_checkpoint()
    assert record is not None
    assert accuracy.measure_due(record.due_on) == 1
    assert record.measurement.status == "unmeasurable"
    assert "not available" in record.measurement.reason
    other = models.AccuracyRecord.objects.create(
        checkpoint_run_id=record.checkpoint_run_id,
        made_on=TODAY - dt.timedelta(days=60),
        due_on=TODAY - dt.timedelta(days=30),
        account_ids=[MAIN],
        projected_total=Decimal(1),
        projected_low=Decimal(1),
        projected_high=Decimal(1),
        input_hash="x",
    )
    shortfall.actuals.closed_ids.append(MAIN)
    assert accuracy.measure_due(TODAY) == 1
    assert "closed" in models.AccuracyMeasurement.objects.get(record=other).reason


def test_accuracy_statistics_need_eight_comparisons(
    owner_client: APIClient, shortfall: Any, monkeypatch: Any
) -> None:
    assert owner_client.get(f"{BASE}/accuracy").json()["comparisons"] == 0
    monkeypatch.setattr(shortfall.actuals, "total_balance", lambda ids, day: Decimal(120000))
    made = accuracy.replay_history(20)
    assert made == 20
    body = owner_client.get(f"{BASE}/accuracy").json()
    assert body["enough_history"] is True and body["message"] is None
    assert Decimal(body["typical_error"]["amount"]) >= 0
    assert 0 <= Decimal(body["within_range_share"]) <= 1
    records = owner_client.get(f"{BASE}/accuracy/records?limit=5").json()
    assert len(records["results"]) == 5 and records["next"] == "5"
    assert any(
        r["status"] == "pending"
        for r in owner_client.get(f"{BASE}/accuracy/records?limit=200").json()["results"]
    )


def test_causes_of_a_large_miss(shortfall: Any) -> None:
    from pfm.forecast.application.ports import ActualEntry

    record = accuracy.make_checkpoint()
    assert record is not None and accuracy.causes(record) == []
    shortfall.actuals.balances[record.due_on] = Decimal(1)
    shortfall.actuals.rows = [
        ActualEntry(MAIN, TODAY + dt.timedelta(days=3), "out", Decimal(25000), "Laptop")
    ]
    accuracy.measure_due(record.due_on)
    record.refresh_from_db()
    kinds = {c["kind"] for c in accuracy.causes(record)}
    assert "unplanned_outflow" in kinds
    models.ForecastRun.objects.filter(id=record.checkpoint_run_id).update(snapshot=None)
    assert accuracy.causes(record) == []
    models.ForecastRun.objects.filter(id=record.checkpoint_run_id).delete()
    assert accuracy.causes(record) == []


def test_a_clock_in_the_future_changes_nothing_stored(shortfall: Any) -> None:
    run = runs.compute("manual")
    set_clock(FixedClock(dt.datetime(2026, 12, 20, tzinfo=dt.UTC)))
    assert runs.status(run)["age_seconds"] > 0
    assert uuid.UUID(str(run.id))

"""Data control (T130), audit coverage (T125), security rules (T124), no money movement (T051)."""

from __future__ import annotations

import io
import json
import uuid
from decimal import Decimal
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import get_resolver
from rest_framework.test import APIClient

from pfm.audit.infrastructure.models import AuditRecord
from pfm.forecast.application import accuracy, data_control
from pfm.forecast.infrastructure import models
from tests.integration.forecast.conftest import MAIN, SECOND
from tests.integration.forecast.test_api_flow import BASE, key, refresh
from tests.integration.forecast.test_planning_flow import candidate, post
from tests.support import forecast_fakes as fakes

pytestmark = pytest.mark.django_db


def actions() -> set[str]:
    return set(AuditRecord.objects.values_list("action", flat=True))


def test_every_change_is_audited(owner_client: APIClient, shortfall: Any) -> None:
    refresh(owner_client)
    shortfall.candidates = fakes.FakeCandidates([candidate("a"), candidate("b")])
    shortfall.ledger_write = fakes.FakeLedgerWrite()
    owner_client.put(f"{BASE}/settings", {"stale_days": 40}, format="json")
    owner_client.put(f"{BASE}/account-minimums/{MAIN}", {"minimum": "5000"}, format="json", **key())
    item = post(
        owner_client,
        "planned-items",
        {
            "name": "Course", "direction": "out", "account_id": MAIN, "amount": "100",
            "recurrence": "one_off", "first_date": "2026-12-20",
        },
    ).json()  # fmt: skip
    owner_client.patch(
        f"{BASE}/planned-items/{item['id']}", {"state": "ended"}, format="json", **key()
    )
    sid = post(owner_client, "scenarios", {"name": "S"}).json()["id"]
    owner_client.patch(f"{BASE}/scenarios/{sid}", {"note": "x"}, format="json", **key())
    over = post(
        owner_client,
        f"scenarios/{sid}/overrides",
        {"kind": "pause_source", "source_ref": "obligation:rent", "from_date": "2026-12-01"},
    ).json()
    owner_client.delete(f"{BASE}/scenarios/{sid}/overrides/{over['id']}")
    first, second = owner_client.get(f"{BASE}/income-proposals").json()["results"]
    post(owner_client, f"income-proposals/{first['id']}/confirm")
    post(owner_client, f"income-proposals/{second['id']}/dismiss")
    owner_client.put(
        f"{BASE}/outliers/{uuid.uuid4()}/decision", {"include": True}, format="json", **key()
    )
    assert {
        "forecast.settings.changed", "forecast.minimum.set", "forecast.planned_item.created",
        "forecast.planned_item.changed", "forecast.scenario.created", "forecast.scenario.changed",
        "forecast.scenario.override_added", "forecast.scenario.override_deleted",
        "forecast.income_proposal.confirmed", "forecast.income_proposal.dismissed",
        "forecast.outlier.decided",
    } <= actions()  # fmt: skip


def test_security_rules(owner_client: APIClient, shortfall: Any) -> None:
    refresh(owner_client)
    for path, body in (
        ("settings", {"hack": 1}),
        ("planned-items", {"hack": 1}),
        ("scenarios", {"hack": 1}),
    ):
        method = owner_client.put if path == "settings" else owner_client.post
        assert method(f"{BASE}/{path}", body, format="json", **key()).status_code == 400
    # A write without an Idempotency-Key is refused.
    assert owner_client.post(f"{BASE}/scenarios", {"name": "x"}, format="json").status_code == 400
    # The same key and body replays the stored answer instead of creating a second scenario.
    headers = key()
    first = owner_client.post(f"{BASE}/scenarios", {"name": "Once"}, format="json", **headers)
    again = owner_client.post(f"{BASE}/scenarios", {"name": "Once"}, format="json", **headers)
    assert first.json() == again.json()
    assert len(owner_client.get(f"{BASE}/scenarios").json()["results"]) == 1


def test_no_forecast_path_moves_money() -> None:
    forecast_routes = [p for p in _routes() if p.startswith("api/v1/forecast")]
    assert forecast_routes
    writes = {
        p: m
        for p, m in _methods().items()
        if p.startswith("api/v1/forecast") and m - {"GET", "HEAD", "OPTIONS"}
    }
    # Everything written under /forecast is a plan or a setting; none is a ledger or transfer path.
    assert not [p for p in writes if "transaction" in p or "transfer" in p or "payment" in p]
    import pathlib

    import pfm.forecast.infrastructure as infra

    root = pathlib.Path(infra.__file__).parent.parent
    for source in root.rglob("*.py"):
        text = source.read_text(encoding="utf-8")
        assert source.name == "ledger.py" or (
            "post_entry" not in text and "journal" not in text.lower()
        )
    ledger_text = (root / "infrastructure/adapters/ledger.py").read_text(encoding="utf-8")
    assert "recurring.create(" in ledger_text and "post_entry" not in ledger_text


def _routes() -> list[str]:
    return list(_methods())


def _methods() -> dict[str, set[str]]:
    from pfm.forecast.api import views

    out: dict[str, set[str]] = {}

    def walk(patterns: Any, prefix: str = "") -> None:
        for p in patterns:
            if hasattr(p, "url_patterns"):
                walk(p.url_patterns, prefix + str(p.pattern))
            else:
                cls = getattr(p.callback, "cls", None)
                if cls is not None and cls.__module__ == views.__name__:
                    verbs = {
                        m.upper()
                        for m in ("get", "post", "put", "patch", "delete")
                        if hasattr(cls, m)
                    }
                    out[prefix + str(p.pattern)] = verbs

    walk(get_resolver().url_patterns)
    return out


def test_export_carries_plans_and_not_runs(owner_client: APIClient, shortfall: Any) -> None:
    refresh(owner_client)
    post(owner_client, "scenarios", {"name": "S"})
    owner_client.put(
        f"{BASE}/account-minimums/{SECOND}", {"minimum": "100"}, format="json", **key()
    )
    exported = data_control.export_plans()
    assert [s["name"] for s in exported["scenarios"]] == ["S"]
    assert exported["account_minimums"][0]["account_id"] == SECOND
    assert "runs" not in json.dumps(exported) and "settings" in exported


def test_delete_removes_everything(
    owner_client: APIClient, shortfall: Any, as_owner_role: None
) -> None:
    refresh(owner_client)
    accuracy.make_checkpoint()
    post(owner_client, "scenarios", {"name": "S"})
    counts = data_control.erase_all()
    assert counts["scenarios"] >= 1 and counts["runs"] >= 1 and counts["fc_accuracy_record"] == 1
    assert models.ForecastRun.objects.count() == 0
    assert models.BalanceFlag.objects.count() == 0
    assert models.Scenario.objects.count() == 0


def test_replay_command(shortfall: Any) -> None:
    out = io.StringIO()
    call_command("replay_forecast_history", "--weeks", "3", stdout=out)
    assert "Created 3 checkpoints" in out.getvalue()
    with pytest.raises(CommandError):
        call_command("replay_forecast_history", "--weeks", "0")
    assert Decimal(1) > 0

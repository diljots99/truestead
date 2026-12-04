"""Snapshots: clash handling, the fixture command, logging and egress (T053, T072)."""

from __future__ import annotations

import datetime as dt
import io
import json
import logging
import socket
import uuid
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from pfm.health.application import compute as comp
from pfm.health.application import settings as settings_app
from pfm.health.application import snapshots
from pfm.health.infrastructure import models as m
from pfm.health.infrastructure import repositories as repo
from tests.unit.health.fakes import query

pytestmark = pytest.mark.django_db


def test_storing_a_snapshot_twice_returns_the_first(household: Any, facts: Any) -> None:
    facts()
    version = settings_app.current_row()
    c = comp.compute(query(), repo.load_version(version))
    first = snapshots.persist(c, version)
    again = snapshots.persist(c, version)
    assert first.id == again.id and m.Snapshot.objects.count() == 1
    results = m.ComponentResult.objects.filter(snapshot=first)
    assert (
        results.count() == 8
        and m.ComponentInput.objects.filter(result__snapshot=first).count() == 10
    )


def test_stored_inputs_rebuild_the_same_outcomes(household: Any, facts: Any) -> None:
    facts("stale-account")
    version = settings_app.current_row()
    c = comp.compute(query(), repo.load_version(version))
    snap = snapshots.persist(c, version)
    rebuilt = repo.outcomes_of(snap)
    assert snapshots.facts_hash(rebuilt) == snapshots.facts_hash(
        [s.outcome for s in c.total.components]
    )
    savings = rebuilt[0]
    assert savings.stale[0].name == "Sample savings account" and savings.window is not None


def test_a_member_scope_snapshot_is_separate(household: Any, facts: Any, member: Any) -> None:
    facts()
    version = settings_app.current_row()
    person = member[1].person_id
    a = snapshots.ensure(query(), version)
    b = snapshots.ensure(query(person=person), version)
    assert a.id != b.id and (a.scope_kind, b.scope_kind) == ("household", "member")
    assert snapshots.for_month(query(person=person)).id == b.id


def test_seed_command_prints_the_worked_example(household: Any) -> None:
    out = io.StringIO()
    call_command(
        "seed_health_fixture",
        scenario="spec-worked-example",
        tenant=str(household["tenant"].id),
        stdout=out,
    )
    body = json.loads(out.getvalue())
    assert body["score_display"] == 83 and body["status"] == "complete"
    with pytest.raises(CommandError):
        call_command("seed_health_fixture", tenant="nope")


def test_logs_and_problems_carry_no_amounts(owner_client: Any, facts: Any, caplog: Any) -> None:
    facts()
    with caplog.at_level(logging.DEBUG):
        owner_client.get("/api/v1/health-score")
        bad = owner_client.get("/api/v1/health-score", {"as_of": "x"})
        owner_client.put(
            "/api/v1/health-score/settings",
            {"weights": {"savings": "1"}},
            format="json",
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
            HTTP_IF_MATCH="1",
        )
    text = " ".join(r.getMessage() for r in caplog.records) + json.dumps(bad.json())
    for figure in ("354000", "1086000", "1490000", "49115", "180000", "300000"):
        assert figure not in text


def test_the_module_makes_no_outbound_network_calls(
    owner_client: Any, facts: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    facts("twelve-months")

    def refuse(*a: Any, **kw: Any) -> None:
        raise AssertionError("network call attempted")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    assert owner_client.get("/api/v1/health-score/history").status_code == 200
    assert owner_client.get("/api/v1/health-score/history/2026-10-31").status_code == 200
    assert dt.date(2026, 11, 30)

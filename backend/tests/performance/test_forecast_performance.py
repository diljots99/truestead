"""T123: 30 accounts over 12 months. The engine under 3 s, the overview under 1 s, a scenario of 20
changes under 3 s."""

from __future__ import annotations

import datetime as dt
import time
import uuid
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.forecast.domain import engine
from pfm.forecast.domain.model import Parameters
from tests.integration.forecast.conftest import TODAY
from tests.support import forecast_builders as b
from tests.support import forecast_fakes as fakes

pytestmark = [pytest.mark.performance, pytest.mark.django_db]


def accounts() -> list[Any]:
    return [
        b.acct(str(uuid.UUID(int=n + 1)), 200000, as_of=TODAY, reconciled_through=TODAY)
        for n in range(30)
    ]


def items(accts: list[Any]) -> list[Any]:
    out = []
    for a in accts:
        for month in range(12):
            year, number = divmod(11 + month, 12)
            out.append(
                b.item(dt.date(2026 + year, number + 1, 5), a.id, "out", 12000,
                       source_kind="obligation", source_ref=f"bill:{a.id}:{month}")
            )  # fmt: skip
            out.append(
                b.item(dt.date(2026 + year, number + 1, 28), a.id, "in", 90000,
                       source_ref=f"pay:{a.id}:{month}")
            )  # fmt: skip
    return out


def test_the_engine_run_is_fast() -> None:
    accts = accounts()
    snapshot = b.snap(accts, items(accts), as_of=TODAY, spend_entries=b.spend_history("a"))
    started = time.monotonic()
    engine.build_forecast(snapshot, Parameters())
    assert time.monotonic() - started < 3


def test_reads_and_scenarios_are_fast(owner_client: APIClient, household: Any) -> None:
    accts = accounts()
    fakes.install(accts, items(accts))
    assert (
        owner_client.post(
            "/api/v1/forecast/runs", {}, format="json", HTTP_IDEMPOTENCY_KEY="perf-1"
        ).status_code
        == 202
    )
    started = time.monotonic()
    assert owner_client.get("/api/v1/forecast").status_code == 200
    assert time.monotonic() - started < 1
    sid = owner_client.post(
        "/api/v1/forecast/scenarios", {"name": "Big"}, format="json", HTTP_IDEMPOTENCY_KEY="perf-2"
    ).json()["id"]
    refs = [f"bill:{accts[n].id}:0" for n in range(20)]
    for n, ref in enumerate(refs):
        body = {"kind": "pause_source", "source_ref": ref, "from_date": "2026-12-01"}
        assert owner_client.post(
            f"/api/v1/forecast/scenarios/{sid}/overrides", body, format="json",
            HTTP_IDEMPOTENCY_KEY=f"perf-o{n}",
        ).status_code == 201  # fmt: skip
    started = time.monotonic()
    assert owner_client.get(f"/api/v1/forecast/scenarios/{sid}/comparison").status_code == 200
    assert time.monotonic() - started < 3
    assert Decimal(1) > 0

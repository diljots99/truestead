"""T052: the planted shortfall is flagged and nothing else."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from pfm.forecast.application import runs
from pfm.forecast.infrastructure import models
from tests.support import f11_fixture as fx
from tests.support import forecast_builders as b

pytestmark = pytest.mark.django_db


def test_the_planted_shortfall_is_flagged_and_nothing_else(household: Any) -> None:
    premium = b.item(
        dt.date(2026, 12, 12), fx.SBI, "out", 200000, source_kind="obligation",
        source_ref="bill:insurance", commitment_class="committed",
    )  # fmt: skip
    fx.install([premium])
    run = runs.compute("manual")
    flags = list(models.BalanceFlag.objects.filter(state="open"))
    assert [(str(f.account_id), f.kind, f.cause_source_ref) for f in flags] == [
        (fx.SBI, "negative", "bill:insurance")
    ]
    assert flags[0].suggestion is not None
    assert runs.matches(run)

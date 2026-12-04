"""T114: weekly checkpoints over six months land inside the range (SC-003)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from pfm.forecast.application import accuracy
from pfm.forecast.infrastructure import models
from tests.support import f11_fixture as fx

pytestmark = pytest.mark.django_db


def test_back_test_over_six_months_lands_inside_the_range(household: Any) -> None:
    fx.install()
    assert accuracy.replay_history(26) == 26
    measured = models.AccuracyMeasurement.objects.filter(status="measured")
    assert measured.count() >= 20
    inside = measured.filter(within_range=True).count()
    assert Decimal(inside) / Decimal(measured.count()) >= Decimal("0.75")
    summary = accuracy.summary()
    assert summary["enough"] is True

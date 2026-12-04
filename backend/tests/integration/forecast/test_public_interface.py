"""T083: the public interface carries labels, assumptions and ranges."""

from __future__ import annotations

import datetime as dt
from typing import Any

import pytest

from pfm.forecast.application import public, runs
from pfm.forecast.application.errors import NoForecastYet
from tests.integration.forecast.conftest import MAIN, TODAY
from tests.integration.forecast.conftest import shortfall as shortfall

pytestmark = pytest.mark.django_db


def test_public_interface(shortfall: Any) -> None:
    with pytest.raises(NoForecastYet):
        public.six_month_position()
    runs.compute("manual")
    point = public.balance_projection(TODAY, 30)
    assert point is not None and point.label == "projection" and point.low <= point.high
    assert public.balance_projection(TODAY, 900) is None
    flags = public.flags()
    assert [f.account_id for f in flags] == [MAIN]
    assert public.flags({"nobody"}) == []
    position = public.six_month_position()
    assert position.label == "projection" and position.assumptions
    assert public.six_month_position("legal").horizon == position.horizon
    year = public.year_end_savings()
    assert year.fy_end == dt.date(2027, 3, 31) and year.label == "projection"
    assert public.year_end_savings("legal").run_id == year.run_id

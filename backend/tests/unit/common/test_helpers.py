"""Clock, UUID v7, templates registry, problem details and the float-money check."""

from __future__ import annotations

import datetime as dt
import uuid
from pathlib import Path
from typing import Any

import pytest

from pfm.common.clock import FixedClock, SystemClock, get_clock, household_today, set_clock
from pfm.common.ids import uuid7


def test_household_today_uses_the_time_zone() -> None:
    late_utc = FixedClock(dt.datetime(2026, 11, 30, 20, 0, tzinfo=dt.UTC))  # 01:30 IST next day
    assert household_today("Asia/Kolkata", late_utc) == dt.date(2026, 12, 1)
    assert household_today("UTC", late_utc) == dt.date(2026, 11, 30)


def test_fixed_clock_requires_aware_time_and_set_clock_returns_previous() -> None:
    with pytest.raises(ValueError):
        FixedClock(dt.datetime(2026, 1, 1))  # noqa: DTZ001
    previous = set_clock(FixedClock(dt.datetime(2026, 1, 1, tzinfo=dt.UTC)))
    assert isinstance(previous, SystemClock)
    assert get_clock().now().year == 2026
    assert SystemClock().now().tzinfo is not None
    set_clock(previous)


def test_uuid7_is_version_7_and_time_ordered() -> None:
    a, b = uuid7(), uuid7()
    assert a.version == 7 and a.variant == uuid.RFC_4122
    assert a.int >> 80 <= b.int >> 80


def test_template_registry() -> None:
    from pfm.ledger.domain import templates

    assert {"expense", "income"} <= set(templates.registered_kinds())
    with pytest.raises(ValueError):
        templates.get_template("nope")
    with pytest.raises(ValueError):
        templates.template("expense")(lambda: ())


def test_float_money_check(tmp_path: Path) -> None:
    from tools import check_no_float_money as check

    bad = tmp_path / "pfm" / "ledger" / "bad.py"
    bad.parent.mkdir(parents=True)
    bad.write_text(
        "from django.db import models\nfrom django.db.models import FloatField\n"
        "x = models.FloatField()\ny = FloatField()\ndef f(amount: float) -> None: ...\n",
        encoding="utf-8",
    )
    assert len(check.problems_in(bad)) == 3
    assert check.main([str(bad)]) == 1
    assert check.main([]) == 0


def test_problem_handler_maps_non_problem_errors() -> None:
    from django.http import Http404
    from rest_framework.exceptions import NotAuthenticated

    from pfm.common.problems import problem_exception_handler
    from pfm.common.tenancy import TenantNotSet

    assert problem_exception_handler(TenantNotSet("x"), {}).status_code == 404  # type: ignore[union-attr]
    assert problem_exception_handler(Http404(), {}).status_code == 404  # type: ignore[union-attr]
    response: Any = problem_exception_handler(NotAuthenticated(), {})
    assert response.status_code == 401 and response.data["code"] == "not_authenticated"
    assert problem_exception_handler(RuntimeError("x"), {}) is None

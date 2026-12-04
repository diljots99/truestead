"""Every forecast table has row-level security; accuracy history is append-only."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from django.db import DatabaseError, connection, transaction

from pfm.forecast.application import accuracy
from tests.integration.forecast.conftest import TODAY

pytestmark = pytest.mark.django_db


def test_every_table_has_row_level_security(household: Any) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relname, relrowsecurity, relforcerowsecurity FROM pg_class "
            r"WHERE relname LIKE 'fc\_%' AND relkind = 'r'"
        )
        rows = cursor.fetchall()
    assert len(rows) >= 14
    assert all(secured and forced for _, secured, forced in rows), rows
    assert all(name.startswith("fc_") for name, _, _ in rows)


def test_accuracy_rows_cannot_be_changed(shortfall: Any) -> None:
    record = accuracy.make_checkpoint()
    assert record is not None
    accuracy.measure_due(TODAY + dt.timedelta(days=40))
    for sql in (
        "UPDATE fc_accuracy_record SET projected_total = 1",
        "DELETE FROM fc_accuracy_record",
        "UPDATE fc_accuracy_measurement SET status = 'measured'",
        "DELETE FROM fc_accuracy_measurement",
    ):
        with (
            pytest.raises(DatabaseError, match=r"append_only|permission denied"),
            transaction.atomic(),
        ):
            with connection.cursor() as cursor:
                cursor.execute(sql)
    assert Decimal(record.projected_total) is not None


def test_one_current_run_and_one_open_flag_per_key(shortfall: Any) -> None:
    from pfm.forecast.application import runs
    from pfm.forecast.infrastructure import models

    runs.compute("manual")
    runs.compute("manual")
    assert models.ForecastRun.objects.filter(role="current").count() == 1
    with pytest.raises(DatabaseError), transaction.atomic():
        flag = models.BalanceFlag.objects.get(state="open")
        models.BalanceFlag.objects.create(
            account_id=flag.account_id,
            kind=flag.kind,
            first_breach_date=flag.first_breach_date,
            last_breach_date=flag.last_breach_date,
            shortfall=flag.shortfall,
            lowest_balance=flag.lowest_balance,
            threshold=flag.threshold,
            opened_run_id=flag.opened_run_id,
            last_seen_run_id=flag.last_seen_run_id,
        )

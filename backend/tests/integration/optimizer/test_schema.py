"""Every optimizer table has row-level security; saved analyses are append-only (SC-007)."""

from __future__ import annotations

from typing import Any

import pytest
from django.db import DatabaseError, connection, transaction

pytestmark = pytest.mark.django_db
TABLES = (
    "optimizer_tax_input",
    "optimizer_settings",
    "optimizer_analysis",
    "optimizer_analysis_state",
    "prepayment_plan",
    "prepayment_plan_item",
)


def test_every_table_has_row_level_security(household: Any) -> None:
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT relname, relrowsecurity, relforcerowsecurity FROM pg_class "
            r"WHERE (relname LIKE 'optimizer\_%' OR relname LIKE 'prepayment\_%') AND relkind = 'r'"
        )
        rows = {name: (a, b) for name, a, b in cursor.fetchall()}
    assert set(TABLES) <= set(rows), rows
    assert all(rows[t] == (True, True) for t in TABLES), rows


def test_analyses_cannot_be_changed_or_removed(owner_client: Any, make_loan: Any) -> None:
    make_loan()
    saved = owner_client.post(
        "/api/v1/optimizer/analyses",
        {"title": "A", "request": {"mode": "lump_sum", "amount": "100000"}},
        format="json",
        HTTP_IDEMPOTENCY_KEY="k-append-only",
    )
    assert saved.status_code == 201, saved.content
    for sql in (
        "UPDATE optimizer_analysis SET title = 'changed'",
        "UPDATE optimizer_analysis SET result = '{}'::jsonb",
        "DELETE FROM optimizer_analysis",
    ):
        with (
            pytest.raises(DatabaseError, match=r"append_only|permission denied"),
            transaction.atomic(),
            connection.cursor() as cursor,
        ):
            cursor.execute(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE optimizer_settings SET objective_ranking = ARRAY['a','b']",
        'UPDATE optimizer_settings SET objective_weights = \'{"x": "1"}\'::jsonb',
    ],
)
def test_settings_constraints(sql: str, owner_client: Any) -> None:
    owner_client.get("/api/v1/optimizer/settings")  # creates the row
    with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as cursor:
        cursor.execute(sql)

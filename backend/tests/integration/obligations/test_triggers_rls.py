"""T011: forced row-level security on every new table and append-only history tables."""

from __future__ import annotations

import pytest
from django.db import DatabaseError, connection, transaction

from pfm.obligations.infrastructure.models import ObligationTerms, OccurrenceEvent
from tests.integration.obligations.conftest import call, new_obligation
from tests.integration.obligations.test_features_api import occs

pytestmark = pytest.mark.django_db


def new_tables() -> list[str]:
    from django.apps import apps

    return sorted(
        m._meta.db_table
        for label in ("obligations", "notifications")
        for m in apps.get_app_config(label).get_models()
    )


def test_every_new_table_has_forced_row_level_security(db) -> None:
    tables = new_tables()
    assert len(tables) >= 28
    with connection.cursor() as c:
        c.execute(
            "SELECT relname, relrowsecurity, relforcerowsecurity "
            "FROM pg_class WHERE relname = ANY(%s)",
            [tables],
        )
        rows = {r[0]: (r[1], r[2]) for r in c.fetchall()}
    assert rows == {t: (True, True) for t in tables}


def test_history_tables_refuse_update_and_delete(owner_client, folks) -> None:
    ob = new_obligation(owner_client, folks)
    occs(owner_client, ob["id"])
    call(
        owner_client,
        "post",
        f"/occurrences/{occs(owner_client, ob['id'])[0]['id']}/skip",
        {"reason": "away"},
    )
    for model, table, column in (
        (ObligationTerms, "ob_obligation_terms", "currency"),
        (OccurrenceEvent, "ob_occurrence_event", "event"),
    ):
        row = model.objects.first()
        assert row is not None
        for sql in (
            f"UPDATE {table} SET {column} = {column} WHERE id = '{row.id}'",
            f"DELETE FROM {table} WHERE id = '{row.id}'",
        ):
            with pytest.raises(DatabaseError), transaction.atomic(), connection.cursor() as c:
                c.execute(sql)

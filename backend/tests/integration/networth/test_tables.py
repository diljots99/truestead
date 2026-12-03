"""T012: RLS, append-only, one active grant per pair, view mark upsert, and no money columns."""

from __future__ import annotations

import datetime as dt
import uuid

import pytest
from django.db import DatabaseError, IntegrityError, connection, transaction

from pfm.networth.infrastructure.models import DashboardShare, DashboardViewMark

pytestmark = pytest.mark.django_db
NOW = dt.datetime(2026, 11, 30, tzinfo=dt.UTC)
A, B = uuid.uuid4(), uuid.uuid4()


def grant(event: str = "granted", at: dt.datetime = NOW) -> DashboardShare:
    return DashboardShare.objects.create(
        grantor_person_id=A, grantee_person_id=B, event=event, event_at=at, created_by="t"
    )


def test_share_rows_cannot_be_changed_or_deleted(household: object) -> None:
    row = grant()
    with pytest.raises(DatabaseError, match=r"append_only|permission denied"), transaction.atomic():
        DashboardShare.objects.filter(pk=row.pk).update(event="withdrawn")
    with pytest.raises(DatabaseError, match=r"append_only|permission denied"), transaction.atomic():
        row.delete()


def test_one_active_grant_per_pair_and_withdraw_then_regrant(household: object) -> None:
    grant()
    with pytest.raises(DatabaseError, match="already shared"), transaction.atomic():
        grant(at=NOW + dt.timedelta(minutes=1))
    grant("withdrawn", NOW + dt.timedelta(minutes=2))
    with pytest.raises(DatabaseError, match="nothing to withdraw"), transaction.atomic():
        grant("withdrawn", NOW + dt.timedelta(minutes=3))
    grant("granted", NOW + dt.timedelta(minutes=4))


def test_cannot_withdraw_what_was_never_granted(household: object) -> None:
    with pytest.raises(DatabaseError, match="nothing to withdraw"), transaction.atomic():
        grant("withdrawn")


def test_cannot_share_with_oneself(household: object) -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        DashboardShare.objects.create(
            grantor_person_id=A, grantee_person_id=A, event="granted", event_at=NOW, created_by="t"
        )


def test_view_mark_is_unique_per_user_and_key(household: object) -> None:
    DashboardViewMark.objects.create(
        user_id=1, view_key="asof:2026-11-30:household:responsibility", viewed_at=NOW
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        DashboardViewMark.objects.create(
            user_id=1, view_key="asof:2026-11-30:household:responsibility", viewed_at=NOW
        )
    DashboardViewMark.objects.create(
        user_id=2, view_key="asof:2026-11-30:household:responsibility", viewed_at=NOW
    )


def test_rows_of_another_household_are_invisible(
    household: object, other_household: object
) -> None:
    grant()
    from pfm.common import tenancy

    tenancy.activate_tenant(other_household["tenant"].id)  # type: ignore[index]
    assert DashboardShare.objects.count() == 0
    assert DashboardViewMark.objects.count() == 0


def test_no_networth_table_has_a_money_column() -> None:
    """FR-024: the dashboard stores no figure."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT table_name, column_name, data_type FROM information_schema.columns "
            "WHERE table_name LIKE 'nw%'"
        )
        rows = cursor.fetchall()
    assert rows
    for table, column, data_type in rows:
        assert data_type not in ("numeric", "money", "double precision", "real"), (table, column)
        assert not any(w in column for w in ("amount", "balance", "value", "total")), (
            table,
            column,
        )

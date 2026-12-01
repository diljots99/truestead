"""T090: US9 scenarios 1 to 4, setting off not unlocking, owner-only lock, DB-level trigger."""

from __future__ import annotations

from itertools import count
from typing import Any

import pytest
from django.db import DatabaseError, connection, transaction
from rest_framework.test import APIClient

from pfm.audit.infrastructure.models import AuditRecord
from pfm.ledger.application import periods, queries
from pfm.ledger.infrastructure.models import Category, JournalEntry, Period, PeriodEvent

pytestmark = pytest.mark.django_db
_keys = count(1)


def post(client: APIClient, url: str, body: dict[str, Any] | None = None) -> Any:
    return client.post(
        f"/api/v1{url}",
        body or {},
        format="json",
        HTTP_IDEMPOTENCY_KEY=f"us9-key-{next(_keys):012d}",
    )


def put_locking(client: APIClient, enabled: bool) -> Any:
    return client.put("/api/v1/settings/period-locking", {"enabled": enabled}, format="json")


def inr(amount: str) -> dict[str, str]:
    return {"amount": amount, "currency": "INR"}


def spend(
    client: APIClient, accounts: dict[str, Any], date: str, amount: str = "450.00", **extra: Any
) -> Any:
    return post(
        client,
        "/transactions",
        {
            "kind": "expense",
            "date": date,
            "description": "Groceries",
            "amount": inr(amount),
            "from_account_id": str(accounts["hdfc"].id),
            **extra,
        },
    )


@pytest.fixture
def reauthenticated(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "pfm.identity.application.auth.recently_authenticated", lambda request: True
    )


def test_scenario_1_with_locking_off_a_late_entry_updates_the_old_month(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    assert owner_client.get("/api/v1/settings/period-locking").json() == {"enabled": False}
    before = queries.account_balance(accounts["hdfc"], __import__("datetime").date(2026, 10, 31))
    response = spend(owner_client, accounts, "2026-10-15")
    assert response.status_code == 201, response.json()
    after = queries.account_balance(accounts["hdfc"], __import__("datetime").date(2026, 10, 31))
    assert after.as_string() == "-450.00" and before.as_string() == "0.00"
    assert (
        owner_client.post(
            "/api/v1/periods/2026-10/lock",
            {},
            format="json",
            HTTP_IDEMPOTENCY_KEY="us9-off-0000000001",
        ).status_code
        == 409
    )  # locking is off


def test_scenario_2_a_locked_month_refuses_new_postings_with_an_explanation(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    assert put_locking(owner_client, True).status_code == 200
    assert post(owner_client, "/periods/2026-10/lock").status_code == 200
    refused = spend(owner_client, accounts, "2026-10-15")
    assert refused.status_code == 422
    assert refused.json()["code"] == "period_locked"
    assert "2026-10" in refused.json()["detail"]
    assert spend(owner_client, accounts, "2026-11-02").status_code == 201  # November is open
    months = {p["month"]: p["state"] for p in owner_client.get("/api/v1/periods").json()}
    assert months["2026-10"] == "locked" and months["2026-11"] == "open"
    assert all(p["fully_reconciled"] is False for p in owner_client.get("/api/v1/periods").json())


def test_the_database_itself_refuses_posting_into_a_locked_month(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    put_locking(owner_client, True)
    draft = owner_client.post(
        "/api/v1/transactions",
        {
            "kind": "expense",
            "date": "2026-10-15",
            "description": "Draft",
            "amount": inr("10.00"),
            "from_account_id": str(accounts["hdfc"].id),
            "post": False,
        },
        format="json",
        HTTP_IDEMPOTENCY_KEY="us9-draft-000000001",
    ).json()
    post(owner_client, "/periods/2026-10/lock")
    with pytest.raises(DatabaseError, match="period_locked"), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("UPDATE journal_entry SET state = 'posted' WHERE id = %s", [draft["id"]])
    assert JournalEntry.objects.get(id=draft["id"]).state == "draft"


def test_scenario_3_a_correction_is_dated_in_the_earliest_open_month_and_linked(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    original = spend(owner_client, accounts, "2026-10-15").json()
    put_locking(owner_client, True)
    post(owner_client, "/periods/2026-10/lock")
    response = post(
        owner_client,
        f"/entries/{original['id']}/corrections",
        {
            "reason": "Wrong amount",
            "replacement": {
                "kind": "expense",
                "date": "2026-10-15",
                "description": "Groceries",
                "amount": inr("540.00"),
                "from_account_id": str(accounts["hdfc"].id),
            },
        },
    )
    assert response.status_code == 201, response.json()
    body = response.json()
    assert body["reversal"]["date"] == "2026-11-01"
    assert body["replacement"]["date"] == "2026-11-01"
    assert "October 2026 is locked" in body["reversal"]["reference_period_note"]
    assert "2026-10-15" in body["replacement"]["reference_period_note"]
    assert body["reversal"]["links"] and body["replacement"]["links"]  # linked to the original
    assert queries.account_balance(accounts["hdfc"]).as_string() == "-540.00"
    # October itself is untouched
    october = queries.account_balance(accounts["hdfc"], __import__("datetime").date(2026, 10, 31))
    assert october.as_string() == "-450.00"


def test_a_correction_in_an_open_month_keeps_its_own_date(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    original = spend(owner_client, accounts, "2026-11-02").json()
    put_locking(owner_client, True)
    response = post(owner_client, f"/entries/{original['id']}/corrections", {"reason": "Mistake"})
    assert response.json()["reversal"]["date"] == "2026-11-02"
    assert response.json()["reversal"]["reference_period_note"] is None


def test_if_every_month_up_to_today_is_locked_a_correction_is_refused(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    original = spend(owner_client, accounts, "2026-11-02").json()
    put_locking(owner_client, True)
    post(owner_client, "/periods/2026-11/lock")
    refused = post(owner_client, f"/entries/{original['id']}/corrections", {"reason": "Mistake"})
    assert refused.status_code == 422
    assert "Every month up to today is locked" in refused.json()["detail"]


def test_scenario_4_unlocking_needs_reauthentication_and_a_reason_and_is_audited(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    put_locking(owner_client, True)
    post(owner_client, "/periods/2026-10/lock")
    without = post(owner_client, "/periods/2026-10/unlock", {"reason": "late bill"})
    assert without.status_code == 401
    assert without.json()["code"] == "reauthentication_required"
    assert Period.objects.get(month="2026-10").state == "locked"


def test_unlock_with_reauthentication(
    owner_client: APIClient, accounts: dict[str, Any], reauthenticated: None
) -> None:
    put_locking(owner_client, True)
    post(owner_client, "/periods/2026-10/lock")
    assert post(owner_client, "/periods/2026-10/unlock", {}).status_code == 400  # no reason
    assert (
        post(owner_client, "/periods/2026-09/unlock", {"reason": "x"}).status_code == 409
    )  # not locked
    assert post(owner_client, "/periods/2026-13/unlock", {"reason": "x"}).status_code == 422
    done = post(owner_client, "/periods/2026-10/unlock", {"reason": "late electricity bill"})
    assert done.status_code == 200 and done.json()["state"] == "open"
    event = PeriodEvent.objects.get(action="unlock")
    assert event.reason == "late electricity bill" and event.reauthenticated_at is not None
    record = AuditRecord.objects.get(action="unlock", object_type="period")
    assert record.after["reason"] == "late electricity bill"
    assert spend(owner_client, accounts, "2026-10-15").status_code == 201


def test_turning_the_setting_off_does_not_unlock_months(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    put_locking(owner_client, True)
    post(owner_client, "/periods/2026-10/lock")
    assert put_locking(owner_client, False).json() == {"enabled": False}
    assert spend(owner_client, accounts, "2026-10-15").status_code == 422
    assert AuditRecord.objects.filter(action="setting_period_locking").count() == 2


def test_only_the_owner_manages_locks_and_a_month_locks_once(
    owner_client: APIClient,
    accounts: dict[str, Any],
    member: tuple[APIClient, Any],
    reauthenticated: None,
) -> None:
    client, _ = member
    assert put_locking(client, True).status_code == 404
    put_locking(owner_client, True)
    assert post(client, "/periods/2026-10/lock").status_code == 404
    assert post(client, "/periods/2026-10/unlock", {"reason": "x"}).status_code == 404
    assert client.get("/api/v1/periods").status_code == 404
    assert post(owner_client, "/periods/2026-10/lock").status_code == 200
    assert post(owner_client, "/periods/2026-10/lock").status_code == 409
    assert post(owner_client, "/periods/2027-06/lock").status_code == 422  # hasn't started
    assert post(owner_client, "/periods/October/lock").status_code == 422


def test_tag_changes_are_refused_in_a_locked_month_in_the_service_and_the_database(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    entry = spend(owner_client, accounts, "2026-10-15").json()
    put_locking(owner_client, True)
    post(owner_client, "/periods/2026-10/lock")
    line = next(ln for ln in entry["lines"] if ln["side"] == "D")
    refused = post(
        owner_client,
        "/category-tags",
        {
            "items": [
                {
                    "entry_id": entry["id"],
                    "line_no": line["line_no"],
                    "category_id": str(Category.objects.get(name="Groceries").id),
                }
            ]
        },
    )
    assert refused.status_code == 422, refused.json()
    assert refused.json()["code"] == "period_locked"
    from pfm.ledger.infrastructure.models import CategoryTag, JournalLine

    row = JournalLine.objects.get(entry_id=entry["id"], line_no=line["line_no"])
    with pytest.raises(DatabaseError, match="period_locked"), transaction.atomic():
        CategoryTag.objects.create(
            line=row,
            version=99,
            category=Category.objects.get(name="Groceries"),
            source="owner",
            recorded_at=__import__("django.utils.timezone", fromlist=["now"]).now(),
            recorded_by="x",
        )


def test_no_reconciliation_prompt_is_raised_in_f01(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    spend(owner_client, accounts, "2026-10-15")
    assert periods.reconciliation_prompt_due("2026-10") is False
    assert all(p["fully_reconciled"] is False for p in owner_client.get("/api/v1/periods").json())


def test_a_registered_reconciliation_check_drives_the_prompt(
    owner_client: APIClient, accounts: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(periods, "_reconciled_checks", [])
    periods.register_reconciled_check(lambda month: month == "2026-10")
    spend(owner_client, accounts, "2026-10-15")
    spend(owner_client, accounts, "2026-11-02")
    months = {p["month"]: p["fully_reconciled"] for p in owner_client.get("/api/v1/periods").json()}
    assert months == {"2026-11": False, "2026-10": True}

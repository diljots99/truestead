"""T072: US6 scenarios 1 to 5, idempotent generation, and expected entries adding ₹0.00 to facts."""

from __future__ import annotations

from itertools import count
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.audit.infrastructure.models import AuditRecord
from pfm.ledger.application import queries, recurring
from pfm.ledger.infrastructure.models import ExpectedEntry, JournalEntry, RecurringItem
from pfm.ledger.infrastructure.tasks import generate_expected_entries

pytestmark = pytest.mark.django_db
_keys = count(1)


def post(client: APIClient, url: str, body: dict[str, Any] | None = None) -> Any:
    return client.post(
        f"/api/v1{url}",
        body or {},
        format="json",
        HTTP_IDEMPOTENCY_KEY=f"us6-key-{next(_keys):012d}",
    )


def inr(amount: str) -> dict[str, str]:
    return {"amount": amount, "currency": "INR"}


def rent(client: APIClient, accounts: dict[str, Any], **extra: Any) -> Any:
    return post(
        client,
        "/recurring-items",
        {
            "name": "Rent",
            "kind": "expense",
            "amount": inr("15000.00"),
            "currency": "INR",
            "from_account_id": str(accounts["hdfc"].id),
            "frequency": "monthly",
            "anchor_day": 5,
            "start_date": "2026-11-05",
            **extra,
        },
    )


def expected(client: APIClient, **query: str) -> list[dict[str, Any]]:
    return client.get("/api/v1/expected-entries", query).json()  # type: ignore[no-any-return]


def pay(client: APIClient, accounts: dict[str, Any], date: str, amount: str) -> str:
    response = post(
        client,
        "/transactions",
        {
            "kind": "expense",
            "date": date,
            "description": "Rent paid",
            "amount": inr(amount),
            "from_account_id": str(accounts["hdfc"].id),
        },
    )
    assert response.status_code == 201, response.json()
    return str(response.json()["id"])


def test_scenario_1_expected_entries_appear_but_change_no_balance_or_total(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    before = queries.account_balance(accounts["hdfc"]).as_string()
    entries_before = JournalEntry.objects.count()
    response = rent(owner_client, accounts)
    assert response.status_code == 201, response.json()
    rows = expected(owner_client)
    assert len(rows) == 13  # 5 Nov 2026 to 5 Nov 2027
    assert rows[0]["occurrence_date"] == "2026-11-05"
    assert rows[0]["label"] == "expected"
    assert rows[0]["expected_amount"] == inr("15000.00")
    assert queries.account_balance(accounts["hdfc"]).as_string() == before == "0.00"
    assert JournalEntry.objects.count() == entries_before  # nothing was posted
    totals = owner_client.get(
        "/api/v1/reports/category-totals", {"from": "2026-01-01", "to": "2027-12-31"}
    ).json()
    assert totals == []


def test_generation_is_idempotent_and_the_daily_task_tops_up(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    rent(owner_client, accounts)
    item = RecurringItem.objects.get()
    assert recurring.materialise(item) == 0
    assert generate_expected_entries() == 0
    assert ExpectedEntry.objects.count() == 13
    ExpectedEntry.objects.filter(occurrence_date__gt="2027-06-01").delete()
    assert generate_expected_entries() == 6
    assert ExpectedEntry.objects.count() == 13


def test_scenario_2_confirming_against_the_actual_posts_nothing_new(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    rent(owner_client, accounts)
    entry_id = pay(owner_client, accounts, "2026-11-06", "15000.00")
    posted = JournalEntry.objects.count()
    first = expected(owner_client)[0]
    response = post(
        owner_client, f"/expected-entries/{first['id']}/confirm", {"entry_id": entry_id}
    )
    assert response.status_code == 200, response.json()
    body = response.json()
    assert body["state"] == "fulfilled"
    assert body["fulfilled_entry_id"] == entry_id
    assert body["difference"] == inr("0.00")
    assert JournalEntry.objects.count() == posted
    assert AuditRecord.objects.filter(action="confirm", object_type="expected_entry").count() == 1


def test_scenario_3_a_different_actual_amount_is_recorded_with_the_difference(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    rent(owner_client, accounts)
    entry_id = pay(owner_client, accounts, "2026-11-06", "15500.00")
    first = expected(owner_client)[0]
    body = post(
        owner_client, f"/expected-entries/{first['id']}/confirm", {"entry_id": entry_id}
    ).json()
    assert body["difference"] == inr("500.00")
    assert queries.account_balance(accounts["hdfc"]).as_string() == "-15500.00"  # the actual stands


def test_scenario_4_a_missed_occurrence_is_overdue_not_paid(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    rent(owner_client, accounts, start_date="2026-10-05")
    overdue = expected(owner_client, state="overdue")
    assert [r["occurrence_date"] for r in overdue] == ["2026-10-05", "2026-11-05"]
    assert {r["state"] for r in overdue} == {"overdue"}
    assert all(r["state"] != "upcoming" for r in overdue)
    upcoming = expected(owner_client, state="upcoming")
    assert upcoming[0]["occurrence_date"] == "2026-12-05"
    window = expected(owner_client, **{"from": "2026-12-01", "to": "2027-01-31"})
    assert [r["occurrence_date"] for r in window] == ["2026-12-05", "2027-01-05"]


def test_scenario_5_skipping_one_and_ending_the_series_leave_the_past_alone(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    rent(owner_client, accounts, start_date="2026-10-05")
    item = RecurringItem.objects.get()
    entry_id = pay(owner_client, accounts, "2026-10-06", "15000.00")
    october, november, december = expected(owner_client)[:3]
    assert (
        post(
            owner_client, f"/expected-entries/{october['id']}/confirm", {"entry_id": entry_id}
        ).status_code
        == 200
    )
    skipped = post(owner_client, f"/expected-entries/{december['id']}/skip").json()
    assert skipped["state"] == "skipped"
    ended = owner_client.patch(
        f"/api/v1/recurring-items/{item.id}", {"state": "ended"}, format="json"
    )
    assert ended.status_code == 200
    assert ended.json()["state"] == "ended"
    remaining = {r["occurrence_date"]: r["state"] for r in expected(owner_client)}
    assert remaining == {
        "2026-10-05": "fulfilled",
        "2026-11-05": "overdue",  # the past is unchanged: still unmatched
        "2026-12-05": "skipped",
    }
    assert JournalEntry.objects.filter(entry_date="2026-10-06").count() == 1
    assert november["state"] == "overdue"


def test_changing_the_amount_rewrites_only_future_upcoming_rows(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    rent(owner_client, accounts, start_date="2026-10-05")
    item = RecurringItem.objects.get()
    response = owner_client.patch(
        f"/api/v1/recurring-items/{item.id}", {"amount": inr("16000.00")}, format="json"
    )
    assert response.status_code == 200, response.json()
    rows = {r["occurrence_date"]: r for r in expected(owner_client)}
    assert rows["2026-10-05"]["expected_amount"] == inr("15000.00")  # already due: unchanged
    assert rows["2026-11-05"]["expected_amount"] == inr("15000.00")
    assert rows["2026-12-05"]["expected_amount"] == inr("16000.00")
    moved = owner_client.patch(
        f"/api/v1/recurring-items/{item.id}",
        {"anchor_day": 10, "end_date": "2027-03-31"},
        format="json",
    )
    assert moved.status_code == 200
    dates = [r["occurrence_date"] for r in expected(owner_client)]
    assert dates[:2] == ["2026-10-05", "2026-11-05"]
    assert dates[2:] == ["2026-12-10", "2027-01-10", "2027-02-10", "2027-03-10"]


def test_unknown_amounts_stay_unknown(owner_client: APIClient, accounts: dict[str, Any]) -> None:
    response = rent(owner_client, accounts, name="Electricity", amount=None)
    assert response.status_code == 201, response.json()
    assert response.json()["amount"] is None
    first = expected(owner_client)[0]
    assert first["expected_amount"] is None
    entry_id = pay(owner_client, accounts, "2026-11-06", "1234.00")
    done = post(
        owner_client, f"/expected-entries/{first['id']}/confirm", {"entry_id": entry_id}
    ).json()
    assert done["difference"] is None


def test_confirm_refusals(owner_client: APIClient, accounts: dict[str, Any]) -> None:
    rent(owner_client, accounts)
    first, second = expected(owner_client)[:2]
    draft = post(
        owner_client,
        "/transactions",
        {
            "kind": "expense",
            "date": "2026-11-06",
            "description": "Draft",
            "amount": inr("100.00"),
            "from_account_id": str(accounts["hdfc"].id),
            "post": False,
        },
    ).json()["id"]
    assert (
        post(
            owner_client, f"/expected-entries/{first['id']}/confirm", {"entry_id": draft}
        ).status_code
        == 422
    )
    other_account = post(
        owner_client,
        "/transactions",
        {
            "kind": "expense",
            "date": "2026-11-06",
            "description": "Card",
            "amount": inr("100.00"),
            "from_account_id": str(accounts["icici"].id),
        },
    ).json()["id"]
    assert (
        post(
            owner_client, f"/expected-entries/{first['id']}/confirm", {"entry_id": other_account}
        ).status_code
        == 422
    )
    entry_id = pay(owner_client, accounts, "2026-11-06", "15000.00")
    assert (
        post(
            owner_client, f"/expected-entries/{first['id']}/confirm", {"entry_id": entry_id}
        ).status_code
        == 200
    )
    assert (
        post(
            owner_client, f"/expected-entries/{first['id']}/confirm", {"entry_id": entry_id}
        ).status_code
        == 409
    )
    assert (
        post(
            owner_client, f"/expected-entries/{second['id']}/confirm", {"entry_id": entry_id}
        ).status_code
        == 409
    )
    assert post(owner_client, f"/expected-entries/{first['id']}/skip").status_code == 409
    missing = "00000000-0000-0000-0000-000000000001"
    assert post(owner_client, f"/expected-entries/{missing}/skip").status_code == 404


def test_income_and_transfer_items_and_their_account_rules(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    salary = post(
        owner_client,
        "/recurring-items",
        {
            "name": "Salary",
            "kind": "income",
            "amount": inr("80000.00"),
            "currency": "INR",
            "to_account_id": str(accounts["hdfc"].id),
            "frequency": "monthly",
            "start_date": "2026-11-01",
        },
    )
    assert salary.status_code == 201, salary.json()
    sip = post(
        owner_client,
        "/recurring-items",
        {
            "name": "SIP",
            "kind": "transfer",
            "amount": inr("5000.00"),
            "currency": "INR",
            "from_account_id": str(accounts["hdfc"].id),
            "to_account_id": str(accounts["icici"].id),
            "frequency": "every_n_months",
            "interval_n": 2,
            "start_date": "2026-11-01",
            "occurrence_limit": 3,
        },
    )
    assert sip.status_code == 201, sip.json()
    sip_rows = [r for r in expected(owner_client) if r["name"] == "SIP"]
    assert [r["occurrence_date"] for r in sip_rows] == ["2026-11-01", "2027-01-01", "2027-03-01"]
    deposit = post(
        owner_client,
        "/transactions",
        {
            "kind": "income",
            "date": "2026-11-02",
            "description": "Pay",
            "amount": inr("80000.00"),
            "to_account_id": str(accounts["hdfc"].id),
        },
    ).json()["id"]
    first_salary = next(r for r in expected(owner_client) if r["name"] == "Salary")
    done = post(
        owner_client, f"/expected-entries/{first_salary['id']}/confirm", {"entry_id": deposit}
    )
    assert done.status_code == 200 and done.json()["difference"] == inr("0.00")
    transfer = post(
        owner_client,
        "/transactions",
        {
            "kind": "transfer",
            "date": "2026-11-02",
            "description": "SIP",
            "amount": inr("5000.00"),
            "from_account_id": str(accounts["hdfc"].id),
            "to_account_id": str(accounts["icici"].id),
        },
    ).json()["id"]
    sip_done = post(
        owner_client, f"/expected-entries/{sip_rows[0]['id']}/confirm", {"entry_id": transfer}
    )
    assert sip_done.status_code == 200


@pytest.mark.parametrize(
    "extra",
    [
        {"frequency": "every_n_days"},
        {"amount": inr("0.00")},
        {"amount": {"amount": "10.00", "currency": "USD"}},
        {"end_date": "2026-01-01"},
        {"from_account_id": None},
        {"category_id": "00000000-0000-0000-0000-000000000001"},
    ],
)
def test_bad_recurring_items_are_refused(
    owner_client: APIClient, accounts: dict[str, Any], extra: dict[str, Any]
) -> None:
    response = rent(owner_client, accounts, **extra)
    assert response.status_code in (404, 422), response.json()
    assert RecurringItem.objects.count() == 0


def test_a_transfer_must_use_two_different_accounts_and_no_category(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    body = {
        "name": "Move",
        "kind": "transfer",
        "amount": inr("10.00"),
        "currency": "INR",
        "from_account_id": str(accounts["hdfc"].id),
        "to_account_id": str(accounts["hdfc"].id),
        "frequency": "weekly",
        "start_date": "2026-11-01",
    }
    assert post(owner_client, "/recurring-items", body).status_code == 422


def test_members_cannot_see_or_manage_recurring_items(
    owner_client: APIClient, accounts: dict[str, Any], member: tuple[APIClient, Any]
) -> None:
    client, _ = member
    rent(owner_client, accounts)
    assert client.get("/api/v1/recurring-items").status_code == 404
    assert client.get("/api/v1/expected-entries").status_code == 404
    assert rent(client, accounts).status_code == 404


def test_ended_series_cannot_be_changed_and_expected_filter_validates(
    owner_client: APIClient, accounts: dict[str, Any]
) -> None:
    rent(owner_client, accounts)
    item = RecurringItem.objects.get()
    assert (
        owner_client.patch(
            f"/api/v1/recurring-items/{item.id}", {"state": "ended"}, format="json"
        ).status_code
        == 200
    )
    again = owner_client.patch(
        f"/api/v1/recurring-items/{item.id}", {"state": "ended"}, format="json"
    )
    assert again.status_code == 200
    changed = owner_client.patch(
        f"/api/v1/recurring-items/{item.id}", {"name": "Flat rent"}, format="json"
    )
    assert changed.status_code == 409
    assert owner_client.get("/api/v1/expected-entries", {"state": "late"}).status_code == 400
    assert owner_client.get("/api/v1/expected-entries", {"from": "yesterday"}).status_code == 400
    listing = owner_client.get("/api/v1/recurring-items").json()
    assert [i["state"] for i in listing] == ["ended"]

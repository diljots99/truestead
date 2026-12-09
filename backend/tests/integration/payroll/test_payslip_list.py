"""The payslip list: pages, order, yearly totals, matched credit dates and one slip in detail."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.payroll.infrastructure.models import Payslip
from tests.integration.payroll.test_payslips import credit

pytestmark = pytest.mark.django_db
URL = "/api/v1/payroll/payslips"


def slip(period: str, net: str = "80000.00", **over: Any) -> Payslip:
    return Payslip.objects.create(
        employer=over.pop("employer", "Test Employer Pvt Ltd"),
        period=dt.date.fromisoformat(period),
        gross=Decimal("100000.00"),
        total_deductions=Decimal("20000.00"),
        net=Decimal(net),
        earnings={"Basic": "60000.00", "Allowance": "40000.00"},
        deductions={"TDS": "15000.00", "PF": "5000.00"},
        content_key=f"key-{period}-{over.get('employer', 'x')}",
        **over,
    )


@pytest.fixture
def slips(household: Any) -> list[Payslip]:
    return [slip(f"2025-{m:02d}-01") for m in (1, 2, 3)] + [slip("2026-01-01"), slip("2026-02-01")]


def test_default_order_is_oldest_first_with_a_matched_credits_date(
    owner_client: APIClient, accounts: dict[str, Any], slips: list[Payslip]
) -> None:
    entry = credit(owner_client, accounts, "2025-01-31", amount=80000)
    Payslip.objects.filter(period=dt.date(2025, 1, 1)).update(
        matched_entry_id=entry, match_state="matched"
    )
    body = owner_client.get(URL).json()
    assert [i["period"] for i in body["items"]][:2] == ["2025-01-01", "2025-02-01"]
    first = body["items"][0]
    assert first["matched_entry_id"] == entry and first["matched_entry_date"] == "2025-01-31"
    assert body["items"][1]["matched_entry_date"] is None
    assert body["next"] is None


def test_newest_first_pages_walk_every_slip_once(
    owner_client: APIClient, slips: list[Payslip]
) -> None:
    seen: list[str] = []
    cursor = ""
    while True:
        body = owner_client.get(URL, {"order": "newest", "page_size": 2, "cursor": cursor}).json()
        seen += [i["period"] for i in body["items"]]
        cursor = body["next"]
        if not cursor:
            break
    assert seen == ["2026-02-01", "2026-01-01", "2025-03-01", "2025-02-01", "2025-01-01"]


def test_a_year_filter_and_bounds_on_the_page_size(
    owner_client: APIClient, slips: list[Payslip]
) -> None:
    assert len(owner_client.get(URL, {"year": 2025}).json()["items"]) == 3
    assert len(owner_client.get(URL, {"page_size": 0}).json()["items"]) == 1
    assert len(owner_client.get(URL, {"page_size": 100000}).json()["items"]) == 5
    assert len(owner_client.get(URL, {"page_size": "x"}).json()["items"]) == 5


def test_a_bad_cursor_is_refused(owner_client: APIClient, slips: list[Payslip]) -> None:
    response = owner_client.get(URL, {"cursor": "abc"})
    assert response.status_code == 400 and "cursor" in str(response.json())


def test_yearly_totals_cover_every_slip_not_just_the_page(
    owner_client: APIClient, slips: list[Payslip]
) -> None:
    Payslip.objects.filter(period=dt.date(2025, 1, 1)).update(match_state="matched")
    totals = owner_client.get(URL, {"page_size": 1}).json()["year_totals"]
    assert [t["year"] for t in totals] == [2026, 2025]
    assert totals[1] == {
        "year": 2025,
        "slips": 3,
        "matched": 1,
        "gross": "300000.0000",
        "total_deductions": "60000.0000",
        "net": "240000.0000",
    }


def test_one_slip_in_detail_and_an_unknown_one_is_not_found(
    owner_client: APIClient, slips: list[Payslip]
) -> None:
    body = owner_client.get(f"{URL}/{slips[0].id}").json()
    assert body["earnings"] == {"Basic": "60000.00", "Allowance": "40000.00"}
    assert body["deductions"]["TDS"] == "15000.00" and body["match_state"] == "unmatched"
    assert owner_client.get(f"{URL}/00000000-0000-0000-0000-000000000001").status_code == 404


def test_a_member_can_read_but_the_list_is_the_households(
    member: tuple[APIClient, Any], slips: list[Payslip]
) -> None:
    client, _ = member
    assert len(client.get(URL).json()["items"]) == 5
    assert client.get(f"{URL}/{slips[0].id}").status_code == 200


def test_a_page_costs_a_fixed_number_of_queries(
    owner_client: APIClient, accounts: dict[str, Any], django_assert_max_num_queries: Any
) -> None:
    entry = credit(owner_client, accounts, "2025-01-31", amount=80000)
    for n in range(60):
        slip(f"{2000 + n // 12}-{n % 12 + 1:02d}-01", matched_entry_id=entry, match_state="matched")
    with django_assert_max_num_queries(12):
        body = owner_client.get(URL, {"page_size": 50}).json()
    assert len(body["items"]) == 50 and body["next"] == "50"


def test_year_totals_come_with_the_first_page_only(
    owner_client: APIClient, slips: list[Payslip]
) -> None:
    first = owner_client.get(URL, {"page_size": 2}).json()
    assert first["year_totals"]
    later = owner_client.get(URL, {"page_size": 2, "cursor": first["next"]}).json()
    assert later["year_totals"] == []

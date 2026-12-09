"""The general ledger route: rows, opening and running balance, totals, paging, visibility."""

from __future__ import annotations

import base64
import datetime as dt
from decimal import Decimal
from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.common.tenancy import current_tenant_id, tenant_context
from pfm.ledger.infrastructure.models import JournalEntry, JournalLine, LedgerAccount

pytestmark = pytest.mark.django_db
URL = "/api/v1/general-ledger"


def post_entry(
    day: str,
    description: str,
    lines: list[tuple[LedgerAccount, str, str]],
    *,
    state: str = "posted",
    kind: str = "journal",
) -> JournalEntry:
    """One invented entry written straight to the tables, lines numbered in the order given."""
    tenant = current_tenant_id()
    entry = JournalEntry.objects.create(
        entry_date=dt.date.fromisoformat(day),
        description=description,
        kind=kind,
        source_type="owner_entry",
        created_by="test",
        state="draft",
        tenant_id=tenant,
    )
    JournalLine.objects.bulk_create(
        JournalLine(
            entry=entry,
            line_no=n,
            ledger_account=account,
            side=side,
            amount=Decimal(amount),
            currency="INR",
            tenant_id=tenant,
        )
        for n, (account, side, amount) in enumerate(lines, start=1)
    )
    if state == "posted":  # lines of a posted entry are frozen, so post last
        JournalEntry.objects.filter(pk=entry.pk).update(state="posted")
    return entry


@pytest.fixture
def books(accounts: dict[str, Any]) -> dict[str, Any]:
    """October: pay in 1000 and a card spend. November: groceries on the card, a bill payment."""
    hdfc, icici = accounts["hdfc"], accounts["icici"]
    income, expenses, equity = accounts["income"], accounts["expenses"], accounts["equity"]
    post_entry("2026-10-05", "Opening", [(hdfc, "D", "1000"), (equity, "C", "1000")])
    post_entry("2026-10-20", "Coffee", [(expenses, "D", "40"), (hdfc, "C", "40")])
    post_entry("2026-11-02", "Salary", [(hdfc, "D", "500"), (income, "C", "500")], kind="income")
    post_entry("2026-11-02", "Groceries", [(expenses, "D", "200"), (icici, "C", "200")])
    post_entry("2026-11-10", "Card bill", [(icici, "D", "150"), (hdfc, "C", "150")])
    post_entry(
        "2026-11-12", "Draft only", [(expenses, "D", "999"), (hdfc, "C", "999")], state="draft"
    )
    return accounts


def get(client: APIClient, **params: Any) -> Any:
    return client.get(URL, params)


def test_every_posted_line_in_posting_order_with_the_other_side_named(
    owner_client: APIClient, books: dict[str, Any]
) -> None:
    body = get(owner_client, **{"from": "2026-11-01", "to": "2026-11-30"}).json()
    rows = body["results"]
    assert [r["description"] for r in rows] == ["Salary"] * 2 + ["Groceries"] * 2 + [
        "Card bill"
    ] * 2
    assert rows[0]["account_name"] == "HDFC Savings"
    assert rows[0]["debit"] == {"amount": "500.00", "currency": "INR"} and rows[0]["credit"] is None
    assert rows[1]["credit"]["amount"] == "500.00" and rows[1]["debit"] is None
    assert rows[0]["against"] == ["Household income"] or len(rows[0]["against"]) == 1
    assert rows[2]["against"] == ["ICICI Card"]
    assert rows[0]["balance"] is None and body["account"] is None
    assert body["opening_balance"] is None and body["closing_balance"] is None
    assert body["totals"] == [{"currency": "INR", "debit": "850.00", "credit": "850.00"}]
    assert body["next"] is None
    assert rows[0]["kind"] == "income" and rows[0]["line_no"] == 1


def test_one_account_gets_an_opening_row_a_running_balance_and_a_closing_balance(
    owner_client: APIClient, books: dict[str, Any]
) -> None:
    body = get(
        owner_client, account_id=books["hdfc"].id, **{"from": "2026-11-01", "to": "2026-11-30"}
    ).json()
    assert body["account"]["name"] == "HDFC Savings"
    assert body["opening_balance"] == {"amount": "960.00", "currency": "INR", "nature": "owned"}
    assert [r["balance"]["amount"] for r in body["results"]] == ["1460.00", "1310.00"]
    assert body["closing_balance"]["amount"] == "1310.00"
    assert body["totals"] == [{"currency": "INR", "debit": "500.00", "credit": "150.00"}]


def test_a_card_balance_is_money_owed_and_runs_in_its_own_direction(
    owner_client: APIClient, books: dict[str, Any]
) -> None:
    body = get(owner_client, account_id=books["icici"].id, **{"from": "2026-11-01"}).json()
    assert body["opening_balance"]["amount"] == "0.00"
    assert [r["balance"]["amount"] for r in body["results"]] == ["200.00", "50.00"]
    assert body["results"][0]["balance"]["nature"] == "owed"
    assert body["closing_balance"]["nature"] == "owed"
    assert body["account"]["type"] == "liability"


def test_without_a_start_date_the_account_opens_at_zero(
    owner_client: APIClient, books: dict[str, Any]
) -> None:
    body = get(owner_client, account_id=books["hdfc"].id, to="2026-10-31").json()
    assert body["opening_balance"]["amount"] == "0.00"
    assert [r["balance"]["amount"] for r in body["results"]] == ["1000.00", "960.00"]


def test_pages_carry_the_running_balance_across_the_cursor(
    owner_client: APIClient, books: dict[str, Any]
) -> None:
    first = get(owner_client, account_id=books["hdfc"].id, page_size=2).json()
    assert [r["balance"]["amount"] for r in first["results"]] == ["1000.00", "960.00"]
    assert first["next"]
    second = get(
        owner_client, account_id=books["hdfc"].id, page_size=2, cursor=first["next"]
    ).json()
    assert [r["balance"]["amount"] for r in second["results"]] == ["1460.00", "1310.00"]
    assert second["next"] is None
    assert second["closing_balance"]["amount"] == "1310.00"
    assert second["opening_balance"]["amount"] == "0.00"


def test_paging_without_an_account_walks_every_line_once(
    owner_client: APIClient, books: dict[str, Any]
) -> None:
    seen: list[tuple[str, int]] = []
    cursor = None
    while True:
        page = get(owner_client, page_size=3, **({"cursor": cursor} if cursor else {})).json()
        seen += [(r["entry_id"], r["line_no"]) for r in page["results"]]
        cursor = page["next"]
        if not cursor:
            break
    assert len(seen) == len(set(seen)) == 10  # five posted entries, two lines each


def test_search_matches_a_description_or_the_start_of_an_entry_id(
    owner_client: APIClient, books: dict[str, Any]
) -> None:
    by_text = get(owner_client, q="grocer").json()
    assert {r["description"] for r in by_text["results"]} == {"Groceries"}
    entry_id = by_text["results"][0]["entry_id"]
    by_id = get(owner_client, q=entry_id[:13]).json()
    assert {r["description"] for r in by_id["results"]} == {"Groceries"}


def test_searching_on_an_account_hides_the_running_balance_it_cannot_vouch_for(
    owner_client: APIClient, books: dict[str, Any]
) -> None:
    body = get(owner_client, account_id=books["hdfc"].id, q="Salary").json()
    assert body["results"] and all(r["balance"] is None for r in body["results"])
    assert body["opening_balance"]["amount"] == "0.00" and body["closing_balance"] is None


def test_an_empty_range_returns_no_rows_and_no_totals(
    owner_client: APIClient, books: dict[str, Any]
) -> None:
    body = get(owner_client, **{"from": "2030-01-01", "to": "2030-01-31"}).json()
    assert body["results"] == [] and body["totals"] == [] and body["next"] is None


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"from": "nope"}, "from"),
        ({"to": "2026-13-45"}, "to"),
        ({"from": "2026-12-01", "to": "2026-11-01"}, "from"),
        ({"account_id": "not-a-uuid"}, "account_id"),
        ({"page_size": "many"}, "page_size"),
        ({"cursor": "!!!"}, "cursor"),
        ({"cursor": base64.urlsafe_b64encode(b"a|b|c").decode()}, "cursor"),
        ({"cursor": base64.urlsafe_b64encode(b"\xff\xfe").decode()}, "cursor"),
    ],
)
def test_bad_parameters_are_refused_in_plain_words(
    owner_client: APIClient, books: dict[str, Any], params: dict[str, str], field: str
) -> None:
    response = get(owner_client, **params)
    assert response.status_code == 400
    assert field in str(response.json())


def test_the_page_size_is_kept_within_bounds(
    owner_client: APIClient, books: dict[str, Any]
) -> None:
    assert len(get(owner_client, page_size=0).json()["results"]) == 1
    assert len(get(owner_client, page_size=100000).json()["results"]) == 10


def test_an_unknown_account_is_not_found(owner_client: APIClient, books: dict[str, Any]) -> None:
    missing = "00000000-0000-0000-0000-000000000001"
    assert get(owner_client, account_id=missing).status_code == 404


def test_it_needs_a_signed_in_household_member(books: dict[str, Any]) -> None:
    assert APIClient().get(URL).status_code in {401, 403}


def test_a_member_sees_entries_touching_their_accounts_with_other_accounts_redacted(
    books: dict[str, Any], member: tuple[APIClient, Any]
) -> None:
    client, _ = member
    body = get(client).json()
    labels = {r["account_name"] for r in body["results"]}
    assert "another household account" in labels or "HDFC Savings" not in labels
    assert "HDFC Savings" not in labels  # an entry with only HDFC lines never shows
    assert {r["description"] for r in body["results"]} == {"Groceries", "Card bill"}
    hidden = [r for r in body["results"] if r["account_name"] == "another household account"]
    assert hidden and all(r["account_id"] is None for r in hidden)
    bill = [r for r in body["results"] if r["description"] == "Card bill"]
    assert any("another household account" in r["against"] for r in bill)
    system = [r for r in body["results"] if r["description"] == "Groceries"]
    assert any(r["account_name"] == "Household expenses" for r in system)


def test_a_member_can_open_their_own_account_but_not_another(
    books: dict[str, Any], member: tuple[APIClient, Any]
) -> None:
    client, _ = member
    own = get(client, account_id=books["icici"].id).json()
    assert own["closing_balance"]["amount"] == "50.00"
    assert get(client, account_id=books["hdfc"].id).status_code == 404


def test_another_households_lines_never_appear(
    owner_client: APIClient, books: dict[str, Any], other_household: Any
) -> None:
    with tenant_context(other_household["tenant"].id):
        cash = LedgerAccount.objects.create(code="THEIR-CASH", name="Their cash", type="asset")
        theirs = LedgerAccount.objects.get(code="SYS-HOUSEHOLD-EXPENSES")
        post_entry("2026-11-03", "Theirs", [(theirs, "D", "50"), (cash, "C", "50")])
    rows = get(owner_client).json()["results"]
    assert rows and "Theirs" not in {r["description"] for r in rows}
    assert get(owner_client, account_id=cash.id).status_code == 404


def test_a_page_costs_a_fixed_number_of_queries(
    owner_client: APIClient, books: dict[str, Any], django_assert_max_num_queries: Any
) -> None:
    hdfc, expenses = books["hdfc"], books["expenses"]
    for n in range(150):
        post_entry(
            (dt.date(2026, 1, 1) + dt.timedelta(days=n)).isoformat(),
            f"Invented spend {n}",
            [(expenses, "D", str(10 + n)), (hdfc, "C", str(10 + n))],
        )
    with django_assert_max_num_queries(12):
        response = get(owner_client, account_id=hdfc.id, page_size=200, **{"from": "2026-01-01"})
    assert response.status_code == 200 and len(response.json()["results"]) == 154
    cursor = get(owner_client, account_id=hdfc.id, page_size=100).json()["next"]
    with django_assert_max_num_queries(12):
        assert (
            get(owner_client, account_id=hdfc.id, page_size=100, cursor=cursor).status_code == 200
        )


def test_a_later_page_of_a_dated_range_starts_from_the_opening_balance(
    owner_client: APIClient, books: dict[str, Any]
) -> None:
    hdfc = books["hdfc"].id
    first = get(owner_client, account_id=hdfc, page_size=1, **{"from": "2026-10-10"}).json()
    assert first["opening_balance"]["amount"] == "1000.00"
    assert [r["balance"]["amount"] for r in first["results"]] == ["960.00"]
    second = get(
        owner_client, account_id=hdfc, page_size=5, cursor=first["next"], **{"from": "2026-10-10"}
    ).json()
    assert [r["balance"]["amount"] for r in second["results"]] == ["1460.00", "1310.00"]

"""An account's transactions: the balance after each line is true however it is paged."""

from __future__ import annotations

from typing import Any

import pytest
from rest_framework.test import APIClient

from pfm.identity.application.membership import add_member
from pfm.ledger.application import accounts_port
from tests.conftest import make_user
from tests.integration.accounts.conftest import inr, post

pytestmark = pytest.mark.django_db


def tx(client: APIClient, kind: str, date: str, amount: str, **extra: Any) -> None:
    body = {
        "kind": kind,
        "date": date,
        "description": extra.pop("description", kind),
        "amount": inr(amount),
    }
    assert post(client, "/transactions", {**body, **extra}).status_code == 201


@pytest.fixture
def busy(owner_client: APIClient, pair: dict[str, Any]) -> dict[str, Any]:
    """HDFC: 50,000 opening, then spends, an income and a draft."""
    out = pair["out"]
    tx(
        owner_client,
        "expense",
        "2026-05-01",
        "500.00",
        from_account_id=out,
        description="Groceries",
    )
    tx(owner_client, "income", "2026-06-01", "2000.00", to_account_id=out, description="Interest")
    tx(owner_client, "expense", "2026-06-01", "300.00", from_account_id=out, description="Fuel")
    assert (
        post(
            owner_client,
            "/transactions",
            {
                "kind": "expense",
                "date": "2026-07-01",
                "description": "Draft",
                "amount": inr("1.00"),
                "from_account_id": out,
                "post": False,
            },
        ).status_code
        == 201
    )
    return pair


def get(client: APIClient, account: dict[str, Any], **params: Any) -> Any:
    return client.get(f"/api/v1/financial-accounts/{account['id']}/transactions", params)


def balances(response: Any) -> list[str]:
    return [row["balance_after"]["amount"] for row in response.json()["results"]]


def test_each_line_shows_the_balance_after_it_and_the_newest_equals_the_account_balance(
    owner_client: APIClient, busy: dict[str, Any]
) -> None:
    response = get(owner_client, busy["hdfc"])
    assert response.status_code == 200 and response.json()["balance_known"] is True
    assert balances(response) == ["51200.00", "51500.00", "49500.00", "50000.00"]
    rows = response.json()["results"]
    assert [r["entry"]["description"] for r in rows][:3] == ["Fuel", "Interest", "Groceries"]
    assert (
        balances(response)[0]
        == owner_client.get(f"/api/v1/financial-accounts/{busy['hdfc']['id']}/balance").json()[
            "balance"
        ]["amount"]
    )


def test_the_balances_are_exact_oldest_first_and_newest_first(
    owner_client: APIClient, busy: dict[str, Any]
) -> None:
    newest = get(owner_client, busy["hdfc"])
    oldest = get(owner_client, busy["hdfc"], order="oldest")
    assert balances(newest) == ["51200.00", "51500.00", "49500.00", "50000.00"]
    assert balances(oldest) == list(reversed(balances(newest)))
    assert balances(oldest) == ["50000.00", "49500.00", "51500.00", "51200.00"]
    first = oldest.json()["results"][0]
    assert first["side"] == "D" and first["amount"] == inr("50000.00")


def test_paging_and_filters_keep_the_true_balance(
    owner_client: APIClient, busy: dict[str, Any]
) -> None:
    first = get(owner_client, busy["hdfc"], page_size=2, order="oldest")
    assert first.json()["next"] == "2" and balances(first) == ["50000.00", "49500.00"]
    second = get(owner_client, busy["hdfc"], page_size=2, order="oldest", cursor="2")
    assert second.json()["next"] is None and balances(second) == ["51500.00", "51200.00"]

    by_words = get(owner_client, busy["hdfc"], q=" FUEL ")
    assert balances(by_words) == ["51200.00"]
    by_date = get(
        owner_client, busy["hdfc"], **{"from": "2026-05-01", "to": "2026-06-01"}, order="oldest"
    )
    assert balances(by_date) == ["49500.00", "51500.00", "51200.00"]
    assert get(owner_client, busy["hdfc"], q="nothing like this").json()["results"] == []


def test_a_credit_card_shows_what_is_owed_after_each_line(
    owner_client: APIClient, register: Any
) -> None:
    card = register(
        type="credit_card",
        institution_code="ICICI",
        nickname="ICICI Card",
        last4="9999",
        opening_balance=inr("8000.00"),
        credit_limit=inr("150000.00"),
        card_network="visa",
    ).json()
    tx(owner_client, "expense", "2026-06-01", "1500.00", from_account_id=card["ledger_account_id"])
    response = get(owner_client, card, order="oldest")
    assert balances(response) == ["8000.00", "9500.00"]
    assert balances(response)[-1] == "9500.00"
    assert owner_client.get(f"/api/v1/financial-accounts/{card['id']}/balance").json()[
        "balance"
    ] == inr("9500.00")


def test_an_unknown_opening_balance_gives_no_running_balance(
    owner_client: APIClient, register: Any
) -> None:
    mystery = register(
        nickname="Mystery", opening_balance=None, institution_code="SBI", last4="5555"
    ).json()
    tx(owner_client, "expense", "2026-06-01", "10.00", from_account_id=mystery["ledger_account_id"])
    body = get(owner_client, mystery).json()
    assert body["balance_known"] is False
    assert [row["balance_after"] for row in body["results"]] == [None]


def test_a_page_costs_a_fixed_number_of_queries(
    owner_client: APIClient, busy: dict[str, Any], django_assert_max_num_queries: Any
) -> None:
    for n in range(12):
        tx(
            owner_client,
            "expense",
            "2026-08-01",
            "1.00",
            from_account_id=busy["out"],
            description=f"Bulk {n}",
        )
    with django_assert_max_num_queries(30):
        response = get(owner_client, busy["hdfc"], page_size=200)
    assert len(response.json()["results"]) == 16


def test_bad_parameters_are_refused_in_plain_words(
    owner_client: APIClient, busy: dict[str, Any]
) -> None:
    for params in ({"cursor": "later"}, {"page_size": "many"}, {"from": "yesterday"}):
        assert get(owner_client, busy["hdfc"], **params).status_code == 422
    assert get(owner_client, busy["hdfc"], page_size="0").status_code == 200


def test_someone_without_access_sees_no_such_account(household: Any, busy: dict[str, Any]) -> None:
    client = APIClient()
    user = make_user("outsider@example.test")
    add_member(user, "Outsider")
    client.force_authenticate(user)
    assert get(client, busy["hdfc"]).status_code == 404


def test_the_port_says_when_nothing_follows(busy: dict[str, Any], household: Any) -> None:
    from pfm.identity.application.membership import actor_for

    actor = actor_for(household["owner"].pk)
    rows, more, views = accounts_port.register(
        actor,
        busy["hdfc"]["ledger_account_id"],
        as_of=__import__("datetime").date(2026, 11, 30),
        date_from=None,
        date_to=None,
        search=None,
        oldest_first=False,
        offset=0,
        limit=50,
    )
    assert len(rows) == 4 and more is False and len(views) == 4

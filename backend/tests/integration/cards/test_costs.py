"""T077, T082: cost per card for a financial year reproduces the fixture totals to the paisa."""

from __future__ import annotations

import json
import pathlib
import uuid
from decimal import Decimal
from typing import Any

import pytest

from pfm.audit.application.services import SYSTEM
from pfm.cards.application import classification
from pfm.cards.infrastructure.models import CardProfile
from pfm.ledger.application import accounts_port
from tests.integration.cards.conftest import call, make_card, spend, tx

pytestmark = pytest.mark.django_db
FIXTURE = json.loads(
    (
        pathlib.Path(__file__).resolve().parents[4]
        / "tests/fixtures/anonymised/f19/fy2025_26_charges.json"
    ).read_text()
)


def post_fixture(client: Any, card: dict[str, Any]) -> list[uuid.UUID]:
    ids = []
    for line in FIXTURE["lines"]:
        if line["side"] == "charge":
            made = spend(client, card, line["date"], line["amount"], line["description"])
        else:
            made = tx(
                client,
                "income",
                line["date"],
                line["amount"],
                to_account_id=card["ledger_account_id"],
                description=line["description"],
            )
        ids.append(uuid.UUID(made["id"]))
    return ids


def test_fy_totals_equal_the_independent_fixture_totals(owner_client, folks) -> None:
    card = make_card(
        owner_client, folks, "Cost card", "5555", "100000.00", open_date=FIXTURE["card_open_date"]
    )
    ids = post_fixture(owner_client, card)
    profile = CardProfile.objects.get(account_id=card["id"])
    lines = accounts_port.entry_lines_on_account(uuid.UUID(card["ledger_account_id"]), ids)
    made = classification.classify_posted(SYSTEM, profile, lines)
    assert len(made) == len(FIXTURE["lines"])
    report = call(
        owner_client, "get", f"/card-costs?financial_year={FIXTURE['financial_year']}"
    ).json()
    [one] = report["cards"]
    assert {t["charge_type"]: t["total"]["amount"] for t in one["types"]} == FIXTURE["expected"][
        "by_type"
    ]
    expected = FIXTURE["expected"]
    assert (one["costs"]["amount"], one["benefits"]["amount"], one["net_cost"]["amount"]) == (
        expected["costs"],
        expected["benefits"],
        expected["net_cost"],
    )
    assert report["net_cost"]["amount"] == expected["net_cost"]
    # every figure drills to its lines
    for row in one["types"]:
        listing = call(
            owner_client,
            "get",
            f"/cards/{card['id']}/costs/lines?from=2025-04-01&to=2026-03-31&charge_type={row['charge_type']}",
        ).json()["results"]
        assert sorted(x["entry_id"] for x in listing) == sorted(row["entry_ids"])
        assert sum(Decimal(x["amount"]["amount"]) for x in listing) == Decimal(
            row["total"]["amount"]
        )
    assert call(
        owner_client, "get", f"/cards/{card['id']}/costs/lines?from=2025-04-01&to=2026-03-31"
    ).json()["results"]
    # outside the year nothing counts
    assert (
        call(owner_client, "get", "/card-costs?financial_year=2024").json()["cards"][0]["types"]
        == []
    )


def test_owner_override_wins_and_is_audited(owner_client, folks) -> None:
    card = make_card(owner_client, folks, "Cost card", "5555", "100000.00", open_date="2025-04-01")
    made = spend(owner_client, card, "2025-06-18", "75.00", "Mystery fee")
    profile = CardProfile.objects.get(account_id=card["id"])
    classification.classify_posted(
        SYSTEM,
        profile,
        accounts_port.entry_lines_on_account(
            uuid.UUID(card["ledger_account_id"]), [uuid.UUID(made["id"])]
        ),
    )
    report = call(owner_client, "get", "/card-costs?financial_year=2025").json()["cards"][0]
    assert [t["charge_type"] for t in report["types"]] == ["other_fee"] and report[
        "needs_type"
    ] == [made["id"]]
    url = f"/cards/{card['id']}/line-types/{made['id']}"
    done = call(owner_client, "put", url, {"charge_type": "cash_advance_fee"})
    assert done.status_code == 200 and done.json()["confidence"] == "owner"
    report = call(owner_client, "get", "/card-costs?financial_year=2025").json()["cards"][0]
    assert [t["charge_type"] for t in report["types"]] == ["cash_advance_fee"] and report[
        "needs_type"
    ] == []
    assert call(owner_client, "put", url, {"charge_type": "bogus"}).status_code == 422
    from pfm.audit.infrastructure.models import AuditRecord

    assert AuditRecord.objects.filter(action="line_type_override").count() == 1


def test_cost_queries_validate_their_dates(owner_client, folks) -> None:
    card = make_card(owner_client, folks)
    assert call(owner_client, "get", "/card-costs").status_code == 422
    assert call(owner_client, "get", "/card-costs?financial_year=abc").status_code == 422
    assert call(owner_client, "get", "/card-costs?from=2026-05-01&to=2026-04-01").status_code == 422
    assert call(owner_client, "get", "/card-costs?from=2026-04-01&to=2026-05-01").status_code == 200
    assert call(owner_client, "get", "/card-costs?from=nonsense&to=2026-05-01").status_code == 422
    assert call(owner_client, "get", f"/cards/{card['id']}/costs/lines").status_code == 422

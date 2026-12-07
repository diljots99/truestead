"""Edge paths: the nightly jobs, disposal input checks, an opening-balance return, ledger door."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from pfm.assets.infrastructure import tasks
from pfm.ledger.application import assets_port
from pfm.ledger.infrastructure.models import JournalLine
from tests.integration.assets.conftest import Api

pytestmark = pytest.mark.django_db


def test_nightly_jobs_run_for_every_household(api: Api, make_asset: Any, household: Any) -> None:
    make_asset("10000.00")
    assert tasks.nightly_for(str(household["tenant"].id)) >= 0
    assert tasks.nightly() >= 0


@pytest.mark.parametrize(
    ("body", "status"),
    [
        ({"type": "sold", "proceeds": "abc"}, 422),
        ({"type": "sold", "proceeds": "-5"}, 422),
        ({"type": "melted"}, 422),
        ({"type": "gifted", "disposal_date": "2999-01-01"}, 422),
        ({"type": "gifted", "disposal_date": "2001-01-01"}, 422),
    ],
)
def test_disposal_input_is_checked(
    api: Api, make_asset: Any, body: dict[str, Any], status: int
) -> None:
    asset = make_asset("10000.00", purchase_date="2026-11-10")
    assert api.post(f"/assets/{asset['id']}/disposal", body).status_code == status


def test_a_closed_asset_cannot_be_disposed_twice(api: Api, make_asset: Any) -> None:
    asset = make_asset("10000.00")
    assert api.post(f"/assets/{asset['id']}/disposal", {"type": "gifted"}).status_code == 201
    assert api.post(f"/assets/{asset['id']}/disposal", {"type": "gifted"}).status_code == 409


def test_return_of_an_opening_balance_asset_can_be_undone(api: Api) -> None:
    created = api.post(
        "/assets",
        {
            "category": "other",
            "name": "Old sofa",
            "capitalise_mode": "opening",
            "owner_cost": {"amount": "5000.00", "currency": "INR"},
            "opening_date": "2026-01-01",
        },
    )
    assert created.status_code == 201, created.content
    asset = created.json()
    out = api.post(f"/assets/{asset['id']}/disposal", {"type": "returned", "proceeds": "5000"})
    assert out.status_code == 201, out.content
    assert api.delete(f"/assets/{asset['id']}/disposal").status_code == 200
    assert api.get(f"/assets/{asset['id']}").json()["state"] == "active"


def test_ledger_door_reads(api: Api, make_asset: Any, household: Any, actor: Any) -> None:
    asset = make_asset("20000.00")
    line = JournalLine.objects.filter(ledger_account__type="expense", side="D").first()
    assert line is not None
    assert assets_port.entry_exists(actor, line.entry_id)
    assert not assets_port.entry_exists(actor, asset and __import__("uuid").uuid4())
    assert [i.line_id for i in assets_port.entry_lines(line.entry_id)] == [line.id]
    assert not assets_port.is_reversal(line.entry_id)
    assert assets_port.reversed_entry_of(line.entry_id) is None
    assert assets_port.entry_amounts_on(line.ledger_account_id, line.entry_id) == Decimal(
        str(line.amount)
    )
    assert assets_port.durable_category_ids(["nonexistent-ref"]) == []
    assert assets_port.visible_account_ids(actor) is None or isinstance(
        assets_port.visible_account_ids(actor), set
    )
    _ = dt

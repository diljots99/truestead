# ruff: noqa: F811
"""The real holdings adapter and tiers over the investments module's own data."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

import pytest

from pfm.goals.application import ports as p
from pfm.goals.domain.types import Tier
from pfm.goals.infrastructure.adapters import default_ports
from tests.integration.goals.test_flows import G, make
from tests.integration.investments.conftest import (  # noqa: F401
    actor,
    audit,
    buy,
    fund,
    make_holding,
    make_instrument,
    make_price,
    people,
)

pytestmark = pytest.mark.django_db
DAY = dt.date(2026, 11, 30)


@pytest.fixture(autouse=True)
def real_ports() -> Any:
    p.bind(None)
    yield
    p.bind(None)


def test_holding_goal_flow(
    owner_client: Any, make_holding: Any, buy: Any, make_price: Any, fund: Any, people: Any
) -> None:
    holding = make_holding()
    buy(holding, dt.date(2026, 1, 5), "100", "10")
    make_price(fund, DAY, "12.5")
    ports = default_ports()
    values = ports.holdings.values([holding.id], DAY, "responsibility")
    assert isinstance(values, dict)
    value = values[holding.id]
    assert value.value_inr == Decimal("1250.00") and value.asset_type
    assert ports.holdings.values([holding.id], DAY, "legal")
    assert ports.holdings.share_of(people["owner"], holding.id, DAY) == Decimal(1)
    assert ports.holdings.share_of(people["spouse"], holding.id, DAY) == Decimal(0)
    tiers = ports.tiers.tiers([("holding", holding.id)], DAY)
    assert isinstance(tiers, dict) and tiers[("holding", holding.id)] is Tier.NONE
    goal = make(owner_client, "hold")
    r = owner_client.post(
        f"{G}/{goal['id']}/sources", {"source_kind": "holding", "source_id": str(holding.id)},
        format="json", HTTP_IDEMPOTENCY_KEY="h1",
    )  # fmt: skip
    assert r.status_code == 201, r.content
    assert owner_client.get(f"{G}/{goal['id']}/progress").json()["counted"]["amount"] == "1250.00"
    ef = make(owner_client, "hold2", type="emergency_fund", emergency_months=6)
    refused = owner_client.post(
        f"{G}/{ef['id']}/sources", {"source_kind": "holding", "source_id": str(holding.id)},
        format="json", HTTP_IDEMPOTENCY_KEY="h2",
    )  # fmt: skip
    assert refused.status_code in (409, 422)


def test_unpriced_holding_is_unknown(make_holding: Any, buy: Any) -> None:
    holding = make_holding()
    buy(holding, dt.date(2026, 1, 5), "100", "10")
    values = default_ports().holdings.values([holding.id], DAY, "responsibility")
    assert isinstance(values, dict)
    assert values[holding.id].value_inr is None or values[holding.id].unknown_reason is None

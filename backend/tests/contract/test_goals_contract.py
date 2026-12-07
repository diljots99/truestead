"""Goals responses match specs/014-financial-goals/contracts/openapi.yaml component schemas."""

# ruff: noqa: F811

from __future__ import annotations

import copy
import datetime as dt
import uuid
from decimal import Decimal
from typing import Any

import jsonschema
import pytest
import yaml
from django.conf import settings

from pfm.goals.application import ports as p
from pfm.goals.infrastructure import models as m
from tests.integration.goals.conftest import fakes  # noqa: F401
from tests.integration.goals.test_flows import G, make, owner_person

pytestmark = pytest.mark.django_db

SPEC = yaml.safe_load(
    (settings.BASE_DIR.parent / "specs/014-financial-goals/contracts/openapi.yaml").read_text(
        encoding="utf-8"
    )
)
STATUS = {"type": "string", "enum": ["Verified", "Derived", "Inferred", "Unknown"]}
MONEY = {
    "type": "object",
    "required": ["amount", "currency"],
    "properties": {"amount": {"type": "string", "pattern": r"^-?\d+\.\d{2}$"},
                   "currency": {"const": "INR"}},
}  # fmt: skip
EXTERNAL = {
    "../../001-ledger-core/contracts/openapi.yaml#/components/schemas/Money": MONEY,
    "../../001-ledger-core/contracts/openapi.yaml#/components/schemas/FactStatus": STATUS,
}


def resolve(node: Any) -> Any:
    if isinstance(node, dict):
        if "$ref" in node:
            ref = node["$ref"]
            if ref in EXTERNAL:
                return copy.deepcopy(EXTERNAL[ref])
            target: Any = SPEC
            for part in ref.removeprefix("#/").split("/"):
                target = target[part]
            return resolve(target)
        return {k: resolve(v) for k, v in node.items() if k not in ("examples", "const")}
    if isinstance(node, list):
        return [resolve(n) for n in node]
    return node


def check(name: str, body: Any) -> None:
    jsonschema.validate(body, resolve({"$ref": f"#/components/schemas/{name}"}))


def test_goal_progress_sources_and_earmarks_match(owner_client: Any, fakes: Any) -> None:
    who = owner_person()
    acct = fakes.account("40000.00", shares={who: Decimal("40000")})
    held = fakes.account("90000.00", shares={who: Decimal("90000")})
    goal = make(owner_client, "ct", inflation_rate="0.05")
    check("Goal", goal)
    r = owner_client.post(
        f"{G}/{goal['id']}/sources", {"source_kind": "account", "source_id": str(acct)},
        format="json", HTTP_IDEMPOTENCY_KEY="ct1",
    )  # fmt: skip
    check("GoalSource", r.json())
    other = make(owner_client, "ct2")
    em = owner_client.post(
        f"{G}/{other['id']}/earmarks", {"account_id": str(held), "amount": "1000.00"},
        format="json", HTTP_IDEMPOTENCY_KEY="ct3",
    ).json()  # fmt: skip
    check("Earmark", em)
    check("Progress", owner_client.get(f"{G}/{goal['id']}/progress").json())
    check("GoalPage", owner_client.get(G).json())
    check("Goal", owner_client.get(f"{G}/{goal['id']}").json())
    summary_url = f"/api/v1/financial-accounts/{held}/earmark-summary"
    check("AccountEarmarkSummary", owner_client.get(summary_url).json())


def test_projection_contributions_and_overview_match(owner_client: Any, fakes: Any) -> None:
    who = owner_person()
    acct = fakes.account("20000.00", shares={who: Decimal("20000")})
    goal = make(owner_client, "cp", planned_monthly={"amount": "3000", "currency": "INR"})
    m.GoalSource.objects.create(
        goal_id=goal["id"], source_kind="account", source_id=acct, linked_by=who,
        linked_on=dt.date(2026, 5, 10),
    )  # fmt: skip
    fakes.flows.accounts[acct] = {
        f"2026-{mo:02d}": p.Flow(Decimal("2500"), Decimal("20")) for mo in range(6, 11)
    }
    check("ProjectionSet", owner_client.get(f"{G}/{goal['id']}/projection").json())
    check("ContributionHistory", owner_client.get(f"{G}/{goal['id']}/contributions").json())
    check("Overview", owner_client.get(f"{G}/overview").json())
    check("RateSettings", owner_client.get(f"{G}/rate-assumptions").json())


def test_emergency_and_outcome_match(owner_client: Any, fakes: Any) -> None:
    fund = make(owner_client, "ce", type="emergency_fund", emergency_months=6, target_amount=None)
    check("EmergencyFundMethod", owner_client.get(f"{G}/{fund['id']}/emergency-fund").json())
    from pfm.goals.application.services import emergency_fund

    emergency_fund.snapshot_all(dt.date(2026, 11, 1))
    check(
        "EmergencyFundSnapshotPage",
        owner_client.get(f"{G}/{fund['id']}/emergency-fund/snapshots").json(),
    )
    check("Goal", fund)
    plain = make(owner_client, "co")
    owner_client.post(f"{G}/{plain['id']}/abandon", format="json", HTTP_IDEMPOTENCY_KEY="co1")
    check("Outcome", owner_client.get(f"{G}/{plain['id']}/outcome").json())


def test_prompts_match(owner_client: Any, fakes: Any) -> None:
    from pfm.goals.application.services import sources

    who = owner_person()
    acct = fakes.account("10.00", shares={who: Decimal(10)})
    goal = make(owner_client, "cpr")
    owner_client.post(
        f"{G}/{goal['id']}/sources", {"source_kind": "account", "source_id": str(acct)},
        format="json", HTTP_IDEMPOTENCY_KEY="cpr1",
    )  # fmt: skip
    sources.end_for_closed_account(acct, dt.date(2026, 11, 30))
    rows = owner_client.get(f"{G}/prompts").json()
    assert rows
    for row in rows:
        check("SourcePrompt", row)
    assert uuid.UUID(rows[0]["id"])

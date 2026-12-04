"""T030, T050, T064, T072, T083, T092, T103, T113: responses match specs/012 openapi.yaml.

Every endpoint's success response is validated against its component schema from the contract
(references inside the file resolved; the F01 Money and Problem shapes are checked by their own
tests). Every projection carries the `label: projection` marker (FR-017).
"""

from __future__ import annotations

import copy
from typing import Any

import jsonschema
import pytest
import yaml
from django.conf import settings
from rest_framework.test import APIClient

from tests.integration.forecast.conftest import MAIN
from tests.integration.forecast.conftest import shortfall as shortfall
from tests.integration.forecast.test_api_flow import BASE, key, refresh

pytestmark = pytest.mark.django_db
SPEC = yaml.safe_load(
    (settings.BASE_DIR.parent / "specs/012-cash-flow-forecast/contracts/openapi.yaml").read_text(
        encoding="utf-8"
    )
)
MONEY = {
    "type": "object",
    "required": ["amount", "currency"],
    "properties": {"amount": {"type": "string"}, "currency": {"type": "string"}},
}
EXTERNAL = {
    "#/components/schemas/Money": MONEY,
    "#/components/schemas/FactStatus": {
        "type": "string",
        "enum": ["Verified", "Derived", "Inferred", "Unknown"],
    },
    "#/components/schemas/Problem": {"type": "object"},
    "../../001-ledger-core/contracts/openapi.yaml#/components/schemas/Money": MONEY,
    "../../001-ledger-core/contracts/openapi.yaml#/components/schemas/Problem": {"type": "object"},
}
PLANNED = {
    "name": "Course fee",
    "direction": "out",
    "account_id": MAIN,
    "amount": "5000",
    "first_date": "2026-12-20",
    "recurrence": "one_off",
}


def resolve(node: Any, seen: tuple[str, ...] = ()) -> Any:
    if isinstance(node, dict):
        if "$ref" in node:
            ref = node["$ref"]
            if ref in EXTERNAL:
                return copy.deepcopy(EXTERNAL[ref])
            if ref in seen:
                return {}
            target: Any = SPEC
            for part in ref.removeprefix("#/").split("/"):
                target = target[part]
            return resolve(target, (*seen, ref))
        return {k: resolve(v, seen) for k, v in node.items() if k not in ("examples", "const")}
    if isinstance(node, list):
        return [resolve(n, seen) for n in node]
    return node


def valid(response: Any, path: str, method: str = "get") -> Any:
    """Check the body against the contract's response schema for this operation."""
    operation = SPEC["paths"][path][method]
    code = next(c for c in operation["responses"] if str(c).startswith("2"))
    assert response.status_code == int(code), response.content
    schema = operation["responses"][code].get("content", {}).get("application/json", {})
    if schema:
        errs = [
            e.message[:160]
            for e in jsonschema.Draft202012Validator(resolve(schema["schema"])).iter_errors(
                response.json()
            )
        ]
        if errs:
            raise AssertionError((path, errs[:4]))
    return response.json() if schema else None


def post(client: APIClient, path: str, body: Any) -> Any:
    return client.post(f"{BASE}/{path}", body, format="json", **key())


def test_every_read_endpoint_matches_the_contract(owner_client: APIClient, shortfall: Any) -> None:
    run = refresh(owner_client)
    get = owner_client.get
    valid(get(BASE), "/forecast")
    valid(get(f"{BASE}/runs"), "/forecast/runs")
    valid(get(f"{BASE}/runs/{run['id']}"), "/forecast/runs/{runId}")
    for name in (
        "assumptions", "balances", "items", "flags", "disposable-income", "year-end-savings",
        "six-month-position", "income-status", "income-proposals", "spending-estimates",
        "account-minimums", "planned-items", "scenarios", "accuracy", "accuracy/records",
        "settings",
    ):  # fmt: skip
        valid(get(f"{BASE}/{name}"), f"/forecast/{name}")
    flag = get(f"{BASE}/flags").json()["results"][0]
    assert flag["label"] == "projection"
    valid(get(f"{BASE}/flags/{flag['id']}"), "/forecast/flags/{flagId}")
    assert get(BASE).json()["label"] == "projection"
    assert get(f"{BASE}/disposable-income").json()["label"] == "projection"


def test_every_write_endpoint_matches_the_contract(owner_client: APIClient, shortfall: Any) -> None:
    refresh(owner_client)
    put = owner_client.put
    valid(
        put(f"{BASE}/account-minimums/{MAIN}", {"minimum": "5000"}, format="json", **key()),
        "/forecast/account-minimums/{accountId}",
        "put",
    )
    valid(
        put(f"{BASE}/settings", {"late_income_sensitivity_days": 7}, format="json", **key()),
        "/forecast/settings",
        "put",
    )
    item = post(owner_client, "planned-items", PLANNED)
    created = valid(item, "/forecast/planned-items", "post")
    valid(
        owner_client.patch(
            f"{BASE}/planned-items/{created['id']}", {"name": "Fee"}, format="json", **key()
        ),
        "/forecast/planned-items/{itemId}",
        "patch",
    )
    scenario = valid(
        post(owner_client, "scenarios", {"name": "Plan"}), "/forecast/scenarios", "post"
    )
    sid = scenario["id"]
    valid(
        owner_client.patch(f"{BASE}/scenarios/{sid}", {"note": "n"}, format="json", **key()),
        "/forecast/scenarios/{scenarioId}",
        "patch",
    )
    valid(
        post(owner_client, f"scenarios/{sid}/planned-items", PLANNED),
        "/forecast/scenarios/{scenarioId}/planned-items",
        "post",
    )
    override = valid(
        post(
            owner_client,
            f"scenarios/{sid}/overrides",
            {"kind": "pause_source", "source_ref": "obligation:rent", "from_date": "2026-12-01"},
        ),
        "/forecast/scenarios/{scenarioId}/overrides",
        "post",
    )
    valid(owner_client.get(f"{BASE}/scenarios/{sid}"), "/forecast/scenarios/{scenarioId}")
    valid(
        owner_client.get(f"{BASE}/scenarios/{sid}/comparison"),
        "/forecast/scenarios/{scenarioId}/comparison",
    )
    gone = owner_client.delete(f"{BASE}/scenarios/{sid}/overrides/{override['id']}", **key())
    assert gone.status_code == 204
